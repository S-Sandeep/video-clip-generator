import io
import os
import tempfile
import unittest
from unittest.mock import patch

import app


class FakeFrameStream:
    def __init__(self, frame_count, active_ranges=None):
        self.frame_count = frame_count
        self.frames_sent = 0
        self.active_ranges = active_ranges or []
        self.static_frame = bytes(160 * 90)
        self.bright_frame = bytes([255]) * (160 * 90)

    def read(self, _size):
        if self.frames_sent == self.frame_count:
            return b''
        frame_index = self.frames_sent
        self.frames_sent += 1
        active = any(
            start <= frame_index < end for start, end in self.active_ranges
        )
        if active:
            return self.bright_frame if frame_index % 2 else self.static_frame
        return self.static_frame

    def close(self):
        pass


class FakeAnalysisProcess:
    def __init__(self, frame_count, active_ranges=None):
        self.stdout = FakeFrameStream(frame_count, active_ranges)
        self.stderr = io.BytesIO()
        self.returncode = 0

    def wait(self):
        return self.returncode

    def poll(self):
        return self.returncode

    def terminate(self):
        self.returncode = -1


class ProcessVideoTests(unittest.TestCase):
    def run_with_frames(self, frame_count, active_ranges, duration, filename='input.mp4'):
        process = FakeAnalysisProcess(frame_count, active_ranges)
        with patch.object(app.subprocess, 'Popen', return_value=process):
            with patch.object(app, '_analyze_audio_energy', return_value=None):
                with patch.object(app, 'get_video_duration', return_value=duration):
                    with patch.object(app, 'create_clip', return_value=True) as create_clip:
                        result, error = app.process_video('input.mp4', filename)
        return result, error, create_clip, process

    def test_creates_only_two_distinct_highlights_from_two_active_parts(self):
        result, error, create_clip, _ = self.run_with_frames(
            361, [(80, 130), (250, 300)], 360
        )

        self.assertIsNone(error)
        self.assertEqual(len(result['clips']), 2)
        self.assertEqual(result['viralScores'], result['trendingScores'])
        self.assertTrue(all(0 <= score <= 100 for score in result['trendingScores']))
        self.assertEqual([call.args[3] for call in create_clip.call_args_list], [29, 29])
        self.assertGreaterEqual(
            abs(result['clipStartTimes'][0] - result['clipStartTimes'][1]), 29
        )

    def test_static_video_does_not_get_evenly_split_into_clips(self):
        result, error, create_clip, _ = self.run_with_frames(301, [], 300)

        self.assertIsNone(error)
        self.assertEqual(result['clips'], [])
        self.assertNotIn('description', result)
        self.assertIn('hashtags', result)
        create_clip.assert_not_called()

    def test_retains_a_single_real_peak_when_absolute_candidate_threshold_is_not_met(self):
        import numpy as np

        activity = np.zeros(300)
        activity[120] = 0.5
        selected = app._select_highlights(activity, 29, 300, np)

        self.assertEqual(len(selected), 1)
        self.assertLessEqual(selected[0][1], selected[0][2])
        self.assertLessEqual(selected[0][2], selected[0][1] + 29)

    def test_rejects_videos_shorter_than_twenty_nine_seconds(self):
        with patch.object(app, 'get_video_duration', return_value=28):
            with patch.object(app, 'create_clip') as create_clip:
                result, error = app.process_video('input.mp4', 'input.mp4')

        self.assertIsNone(result)
        self.assertIn('at least 29 seconds', error)
        create_clip.assert_not_called()

    def test_single_highlight_gets_a_29_second_clip_and_category(self):
        result, error, create_clip, _ = self.run_with_frames(
            301, [(80, 130)], 300, 'fighting_game.mp4'
        )

        self.assertIsNone(error)
        self.assertEqual(len(result['clips']), 1)
        self.assertEqual(result['category'], 'Gaming')
        self.assertEqual(result['clipDurations'], [29])
        self.assertLess(max(result['clipDurations']), 30)
        self.assertEqual(
            create_clip.call_args.args[2:],
            (result['clipStartTimes'][0], 29),
        )

    def test_exactly_twenty_nine_seconds_can_create_one_clip(self):
        result, error, create_clip, _ = self.run_with_frames(
            30, [(0, 30)], 29
        )

        self.assertIsNone(error)
        self.assertEqual(len(result['clips']), 1)
        self.assertEqual(result['clipDurations'], [29])
        create_clip.assert_called_once()

    def test_scans_source_beyond_thirty_minutes(self):
        result, error, _, analysis = self.run_with_frames(
            1901, [(800, 850)], 1900
        )

        self.assertIsNone(error)
        self.assertEqual(len(result['clips']), 1)
        self.assertEqual(analysis.stdout.frames_sent, 1901)

    def test_short_activity_peak_is_centered_in_clip_and_score_is_not_rank_normalized(self):
        import numpy as np

        activity = np.zeros(300)
        activity[120:125] = 1.0
        selected = app._select_highlights(activity, 29, 300, np)

        self.assertEqual(len(selected), 1)
        score, start_time, event_time = selected[0]
        self.assertLess(abs(start_time + 14.5 - event_time), 3)
        self.assertLess(round(score * 100), 100)

    def test_strong_audio_event_can_rank_when_visual_motion_is_flat(self):
        import numpy as np

        motion = np.zeros(200)
        audio = np.zeros(200)
        audio[70:115] = 1.0
        activity = app._combine_activity(motion, audio, np)
        selected = app._select_highlights(activity, 29, 200, np)

        self.assertEqual(len(selected), 1)
        self.assertTrue(70 <= selected[0][2] <= 115)

    def test_analysis_failure_is_reported_without_timing_fallback(self):
        with patch.object(app.subprocess, 'Popen', side_effect=OSError('ffmpeg unavailable')):
            with patch.object(app, 'get_video_duration', return_value=300):
                with patch.object(app, 'create_clip') as create_clip:
                    result, error = app.process_video('input.mp4', 'input.mp4')

        self.assertIsNone(result)
        self.assertIn('Could not analyze the full video', error)
        create_clip.assert_not_called()

    def test_classifies_categories_from_available_metadata(self):
        self.assertEqual(app.classify_video('Live concert music'), 'Music')
        self.assertEqual(app.classify_video('Sports football match'), 'Sports')
        self.assertEqual(app.classify_video('Interview podcast'), 'Podcast / Interview')
        self.assertEqual(app.classify_video('Nature documentary'), 'Documentary')
        self.assertEqual(app.classify_video('fighting game stream'), 'Gaming')
        self.assertEqual(app.classify_video('random upload'), 'Unclassified')

    def test_youtube_uses_merged_download_path_and_video_metadata(self):
        class FakeYtDlp:
            def __init__(self, prepared_path):
                self.prepared_path = prepared_path

            def __enter__(self):
                return self

            def __exit__(self, _type, _value, _traceback):
                return False

            def extract_info(self, _url, download):
                self.download = download
                return {
                    'title': 'A live music concert',
                    'categories': ['Music'],
                    'tags': ['live performance'],
                    'requested_downloads': [],
                }

            def prepare_filename(self, _info):
                return self.prepared_path

        with tempfile.TemporaryDirectory() as temp_dir:
            merged_path = os.path.join(temp_dir, 'video.mp4')
            prepared_path = os.path.join(temp_dir, 'video.webm')
            with open(merged_path, 'wb') as video_file:
                video_file.write(b'test video')

            with patch.dict(app.app.config, {'UPLOAD_FOLDER': temp_dir}):
                with patch.object(
                    app.yt_dlp,
                    'YoutubeDL',
                    return_value=FakeYtDlp(prepared_path),
                ):
                    with patch.object(
                        app,
                        'process_video',
                        return_value=({'clips': [], 'viralScores': []}, None),
                    ) as process_video:
                        response = app.app.test_client().post(
                            '/youtube',
                            json={'url': 'https://www.youtube.com/watch?v=video'},
                        )

        self.assertEqual(response.status_code, 200)
        process_video.assert_called_once_with(
            merged_path,
            'video.mp4',
            video_title='A live music concert Music live performance',
        )

    def test_youtube_bot_verification_error_suggests_uploading_source(self):
        error = app.yt_dlp.utils.DownloadError(
            "Sign in to confirm you're not a bot"
        )
        with patch.object(app.yt_dlp, 'YoutubeDL', side_effect=error):
            response = app.app.test_client().post(
                '/youtube',
                json={'url': 'https://www.youtube.com/watch?v=video'},
            )

        self.assertEqual(response.status_code, 403)
        self.assertIn('upload the source video file', response.json['error'])
        self.assertIn('Do not provide browser cookies', response.json['error'])


if __name__ == '__main__':
    unittest.main()
