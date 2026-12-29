# Configuration
import os
from werkzeug.utils import secure_filename
import subprocess
from flask import Flask, render_template, request, jsonify, send_from_directory, send_file
from urllib.parse import urlparse
import yt_dlp

UPLOAD_FOLDER = 'uploads'
CLIP_FOLDER = 'clips'
ALLOWED_EXTENSIONS = {'mp4', 'webm', 'ogg', 'mov', 'avi'}
MAX_CONTENT_LENGTH = 2 * 1024 * 1024 * 1024  # 2 GB
YTDL_FORMAT = ''  # Let yt-dlp choose the best format (by not specifying)
CLIP_DURATION_SECONDS = 29
MIN_HIGHLIGHT_EVENT_GAP_SECONDS = 55

app = Flask(
    __name__,
    template_folder="../frontend",
    static_folder="../frontend",
    static_url_path="/static",
)

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
app.config['CLIP_FOLDER'] = CLIP_FOLDER
app.config['MAX_CONTENT_LENGTH'] = MAX_CONTENT_LENGTH

# Ensure directories exist
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
os.makedirs(CLIP_FOLDER, exist_ok=True)

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_video_duration(video_path):
    "Get video duration in seconds using ffprobe"
    try:
        cmd = [
            'ffprobe', '-v', 'error', '-show_entries', 'format=duration',
            '-of', 'default=noprint_wrappers=1:nokey=1', video_path
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return float(result.stdout.strip())
    except Exception as e:
        print(f"Error getting video duration: {e}")
        return None

def create_clip(input_path, output_path, start_time, duration):
    "Create a video clip using ffmpeg"
    try:
        cmd = [
            'ffmpeg', '-y', '-ss', str(start_time), '-i', input_path,
            '-t', str(duration),
            '-c:v', 'libx264', '-preset', 'veryfast', '-c:a', 'aac',
            '-avoid_negative_ts', 'make_zero',
            '-fflags', '+genpts',
            output_path
        ]
        # Debug: print the command
        print(f"FFmpeg command: {' '.join(cmd)}")
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        # Debug: print output if needed
        # print(f"FFmpeg stdout: {result.stdout}")
        # print(f"FFmpeg stderr: {result.stderr}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"FFmpeg error: {e}")
        print(f"FFmpeg stdout: {e.stdout}")
        print(f"FFmpeg stderr: {e.stderr}")
        return False
    except Exception as e:
        print(f"Unexpected error in create_clip: {e}")
        return False

def classify_video(title):
    """Infer a broad content category from the available title or YouTube metadata."""
    text = (title or '').lower()
    categories = (
        ('Gaming', ('gaming', 'gameplay', 'video game', 'game stream', 'esports',
                    'esport', 'fighting game')),
        ('Sports', ('sports', 'football', 'soccer', 'basketball', 'cricket', 'tennis',
                    'boxing', 'mma', 'ufc', 'wrestling', 'match highlights')),
        ('Music', ('music', 'song', 'official audio', 'official video', 'concert',
                   'singer', 'live performance', 'album')),
        ('Podcast / Interview', ('podcast', 'interview', 'conversation', 'talk show',
                                 'discussion', ' Q&a')),
        ('Documentary', ('documentary', 'docuseries', 'history of', 'wildlife',
                         'nature documentary', 'investigation')),
    )
    for category, keywords in categories:
        if any(keyword in text for keyword in keywords):
            return category
    return 'Unclassified'


def _normalize_signal(values, np):
    values = np.asarray(values, dtype=float)
    if not values.size:
        return values
    lower, upper = np.percentile(values, [10, 95])
    if upper <= lower:
        scale = 255.0 if float(np.max(values)) <= 255 else 32768.0
        return np.clip(values / scale, 0.0, 1.0)
    return np.clip((values - lower) / (upper - lower), 0.0, 1.0)


def _combine_activity(motion_activity, audio_activity, np):
    motion_is_informative = (
        float(np.max(motion_activity)) > 0.05
        and float(np.std(motion_activity)) > 0.01
    )
    audio_is_informative = (
        float(np.max(audio_activity)) > 0.05
        and float(np.std(audio_activity)) > 0.01
    )
    if motion_is_informative and audio_is_informative:
        return 0.5 * motion_activity + 0.5 * audio_activity
    if audio_is_informative:
        return audio_activity
    return motion_activity


def _analyze_audio_energy(video_path, np):
    """Return quarter-second audio RMS values, or None when the source has no usable audio."""
    command = [
        'ffmpeg', '-v', 'error', '-i', video_path, '-vn', '-ac', '1',
        '-ar', '8000', '-f', 's16le', 'pipe:1',
    ]
    analysis = None
    try:
        analysis = subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        samples_per_window = 2000
        window_bytes = samples_per_window * 2
        read_size = 256 * 1024
        audio_scores = []
        pending = b''
        while True:
            chunk = analysis.stdout.read(read_size)
            if not chunk:
                break
            pending += chunk
            complete_bytes = len(pending) - len(pending) % window_bytes
            if complete_bytes:
                windows = np.frombuffer(
                    pending[:complete_bytes], dtype=np.int16
                ).reshape(-1, samples_per_window)
                rms_scores = np.sqrt(
                    np.mean(windows.astype(np.float32) ** 2, axis=1)
                )
                audio_scores.extend(rms_scores.tolist())
                pending = pending[complete_bytes:]

        if len(pending) >= 2:
            samples = np.frombuffer(pending[:len(pending) - len(pending) % 2], dtype=np.int16)
            if samples.size:
                audio_scores.append(float(np.sqrt(np.mean(samples.astype(float) ** 2))))

        analysis.stdout.close()
        stderr = analysis.stderr.read().decode('utf-8', errors='replace')
        analysis.stderr.close()
        if analysis.wait() != 0:
            print(f"Audio analysis unavailable: {stderr.strip()}")
            return None
        return audio_scores
    except (OSError, RuntimeError, ValueError) as error:
        if analysis is not None and analysis.poll() is None:
            analysis.terminate()
            analysis.wait()
        print(f"Audio analysis unavailable: {error}")
        return None


def _select_highlights(activity, clip_duration, duration, np):
    max_start = max(0, int(duration - clip_duration))
    activity = np.asarray(activity, dtype=float)
    if not activity.size:
        return []

    cumulative = np.concatenate(([0.0], np.cumsum(activity)))
    event_activity = np.empty(len(activity), dtype=float)
    for second in range(len(activity)):
        window_start = max(0, second - 2)
        window_end = min(len(activity), second + 3)
        event_activity[second] = (
            cumulative[window_end] - cumulative[window_start]
        ) / (window_end - window_start)

    candidate_starts = set(range(0, max_start + 1, 5))
    candidate_starts.add(max_start)
    ranked_peak_indices = sorted(
        range(len(event_activity)),
        key=lambda index: event_activity[index],
        reverse=True,
    )
    peak_indices = []
    for peak_index in ranked_peak_indices:
        if all(abs(peak_index - chosen_peak) >= 15 for chosen_peak in peak_indices):
            peak_indices.append(peak_index)
        if len(peak_indices) == 8:
            break
    for peak_index in peak_indices:
        centered_start = int(round(peak_index - clip_duration / 2))
        candidate_starts.add(min(max(0, centered_start), max_start))

    candidates = []
    for start in sorted(candidate_starts):
        window = activity[start:start + clip_duration]
        if len(window) == clip_duration:
            window_events = event_activity[start:start + clip_duration]
            peak_offset = int(np.argmax(window_events))
            peak_activity = float(window_events[peak_offset])
            peak_time = start + peak_offset
            center = start + (clip_duration / 2)
            center_proximity = max(
                0.0, 1.0 - abs(peak_time - center) / (clip_duration / 2)
            )
            score = (
                0.25 * float(np.mean(window))
                + 0.20 * float(np.percentile(window, 95))
                + 0.40 * peak_activity
                + 0.15 * peak_activity * center_proximity
            )
            candidates.append((score, start, peak_time))

    if not candidates:
        return []
    scores = np.asarray([score for score, _, _ in candidates])
    threshold = float(np.median(scores)) + max(0.08, 0.35 * float(np.std(scores)))
    if len(candidates) == 1:
        threshold = 0.2

    selected = []
    for score, start, peak_time in sorted(candidates, reverse=True):
        if score < threshold:
            continue
        if all(
            abs(start - chosen_start) >= clip_duration
            and abs(peak_time - chosen_peak)
            >= max(clip_duration + 15, MIN_HIGHLIGHT_EVENT_GAP_SECONDS)
            for _, chosen_start, chosen_peak in selected
        ):
            selected.append((score, start, peak_time))
        if len(selected) == 4:
            break
    if (
        not selected
        and float(np.max(activity)) >= 0.1
        and float(np.std(activity)) >= 0.01
    ):
        selected.append(max(candidates, key=lambda candidate: candidate[0]))
    return sorted(selected, reverse=True)


def process_video(video_path, video_filename, video_title=None):
    """Scan a video's full duration and create up to four distinct, high-activity clips."""
    duration = get_video_duration(video_path)
    if duration is None:
        return None, "Could not determine video duration"

    clip_duration = min(CLIP_DURATION_SECONDS, int(duration))
    if clip_duration < CLIP_DURATION_SECONDS:
        return None, (
            f"Video must be at least {CLIP_DURATION_SECONDS} seconds long "
            "to create clips"
        )

    try:
        import numpy as np

        frame_width = 160
        frame_height = 90
        frame_size = frame_width * frame_height
        command = [
            'ffmpeg', '-v', 'error', '-i', video_path,
            '-vf', 'fps=1,scale=160:90,format=gray',
            '-f', 'rawvideo', '-pix_fmt', 'gray', 'pipe:1',
        ]
        analysis = subprocess.Popen(
            command, stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        motion_scores = []
        previous_frame = None
        try:
            while True:
                raw_frame = analysis.stdout.read(frame_size)
                if not raw_frame:
                    break
                if len(raw_frame) != frame_size:
                    raise RuntimeError("FFmpeg returned an incomplete analysis frame")

                frame = np.frombuffer(raw_frame, dtype=np.uint8).reshape(
                    (frame_height, frame_width)
                )
                if previous_frame is not None:
                    difference = np.abs(
                        frame.astype(np.int16) - previous_frame.astype(np.int16)
                    )
                    motion_scores.append(float(np.mean(difference)))
                previous_frame = frame
        except Exception:
            if analysis.poll() is None:
                analysis.terminate()
                analysis.wait()
            raise
        finally:
            analysis.stdout.close()

        analysis_stderr = analysis.stderr.read().decode('utf-8', errors='replace')
        analysis.stderr.close()
        if analysis.wait() != 0:
            raise RuntimeError(f"FFmpeg video analysis failed: {analysis_stderr.strip()}")
        if len(motion_scores) < 2:
            raise RuntimeError("Not enough video frames to analyze")

        motion_activity = _normalize_signal(motion_scores, np)
        audio_scores = _analyze_audio_energy(video_path, np)
        if audio_scores:
            quarter_second_audio = _normalize_signal(audio_scores, np)
            required_audio_samples = len(motion_activity) * 4
            quarter_second_audio = np.pad(
                quarter_second_audio[:required_audio_samples],
                (0, max(0, required_audio_samples - len(quarter_second_audio))),
            )
            audio_activity = quarter_second_audio.reshape(-1, 4).max(axis=1)
            activity = _combine_activity(motion_activity, audio_activity, np)
        else:
            activity = motion_activity

        selected = _select_highlights(
            activity, clip_duration, duration, np
        )
    except (OSError, RuntimeError, ValueError) as error:
        return None, f"Could not analyze the full video: {error}"

    title = (video_title or os.path.splitext(video_filename)[0]).replace('_', ' ')
    category = classify_video(title)
    clip_urls = []
    clip_start_times = []
    clip_durations = []
    trending_scores = []
    event_times = []
    base_name = os.path.splitext(video_filename)[0]

    for index, (score, start_time, event_time) in enumerate(selected, start=1):
        clip_filename = f"{base_name}_clip_{index}.mp4"
        clip_path = os.path.join(app.config['CLIP_FOLDER'], clip_filename)

        if create_clip(video_path, clip_path, start_time, clip_duration):
            clip_urls.append(f"/clips/{clip_filename}")
            clip_start_times.append(start_time)
            clip_durations.append(clip_duration)
            trending_scores.append(round(100 * score))
            event_times.append(event_time)
        else:
            return None, f"Could not create highlight clip at {start_time} seconds"

    hashtags = "#VideoHighlights #BestMoments #Trending #MustWatch"

    return {
        'clips': clip_urls,
        'viralScores': trending_scores,
        'trendingScores': trending_scores,
        'clipStartTimes': clip_start_times,
        'clipDurations': clip_durations,
        'eventTimes': event_times,
        'category': category,
        'categoryBasis': 'upload filename or YouTube title/tags (keyword inference)',
        'hashtags': hashtags
    }, None
# Routes
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/upload', methods=['POST'])
def upload_video():
    if 'video' not in request.files:
        return jsonify({'error': 'No video file provided'}), 400
    file = request.files['video']
    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    if not allowed_file(file.filename):
        return jsonify({'error': 'File type not allowed'}), 400
    filename = secure_filename(file.filename)
    video_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    file.save(video_path)
    result, error = process_video(video_path, filename)
    if error:
        return jsonify({'error': error}), 500
    return jsonify(result)

@app.route('/youtube', methods=['POST'])
def youtube_video():
    data = request.get_json()
    if not data or 'url' not in data:
        return jsonify({'error': 'No YouTube URL provided'}), 400
    url = data['url']
    if not isinstance(url, str):
        return jsonify({'error': 'Invalid YouTube URL'}), 400
    parsed_url = urlparse(url)
    hostname = (parsed_url.hostname or '').lower()
    if parsed_url.scheme not in {'http', 'https'} or not (
        hostname == 'youtu.be' or hostname == 'youtube.com' or hostname.endswith('.youtube.com')
    ):
        return jsonify({'error': 'Please provide a valid YouTube URL'}), 400
    try:
        # Download video using yt-dlp with timeouts and optimizations for speed
        ydl_opts = {
            'format': 'bestvideo+bestaudio/best',  # More robust format selection
            'merge_output_format': 'mp4',
            'socket_timeout': 20,  # Reduced timeout for faster failure
            'outtmpl': os.path.join(app.config['UPLOAD_FOLDER'], '%(id)s.%(ext)s'),
            'quiet': True,  # Reduced output for Windows Unicode compatibility
            'no_warnings': True,
            'noplaylist': True,
        }
        # Removed print for Windows Unicode compatibility
        # print(f"Downloading YouTube video: {url}")
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            video_filename = ydl.prepare_filename(info)
            candidate_paths = [
                video_filename,
                os.path.splitext(video_filename)[0] + '.mp4',
            ]
            requested_downloads = info.get('requested_downloads', [])
            candidate_paths.extend(
                download.get('filepath')
                for download in requested_downloads
                if download.get('filepath')
            )
            video_filename = next(
                (path for path in candidate_paths if os.path.isfile(path)),
                None,
            )
            if video_filename is None:
                raise FileNotFoundError("YouTube download completed, but the video file was not found")

            metadata = [
                info.get('title', ''),
                *(info.get('categories') or []),
                *(info.get('tags') or []),
            ]
            result, error = process_video(
                video_filename,
                os.path.basename(video_filename),
                video_title=' '.join(str(value) for value in metadata if value),
            )
            if error:
                return jsonify({'error': error}), 500
            return jsonify(result)
    except yt_dlp.utils.DownloadError as e:
        message = str(e)
        if "Sign in to confirm" in message:
            return jsonify({
                'error': (
                    "YouTube requires account verification for this video and is "
                    "blocking automated access. For a video you own or are authorized "
                    "to process, upload the source video file instead. Do not provide "
                    "browser cookies to this app."
                )
            }), 403
        return jsonify({'error': message}), 500
    except Exception as e:
        # Removed print for Windows Unicode compatibility
        # print(f"YouTube processing error: {e}")
        # import traceback
        # traceback.print_exc()
        return jsonify({'error': str(e)}), 500

@app.route('/clips/<filename>')
def serve_clip(filename):
    return send_from_directory(app.config['CLIP_FOLDER'], filename)

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)
