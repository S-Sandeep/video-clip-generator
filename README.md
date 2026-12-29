# Video Clip Generator

A web application that allows users to upload local videos or provide YouTube links and generate up to four downloadable highlight clips and suggested hashtags.

## Features

- Upload local video files (MP4, WebM, OGG, etc.)
- Process YouTube links (downloads video using yt-dlp)
- Scans the full video and selects up to four distinct, non-overlapping highlights
- Creates clips up to 29 seconds long
- Ranks selected clips using audio/visual activity, with extra weight on brief peaks and their position in the clip
- Infers a broad category from the filename or available YouTube title/tags
- Provides download links for each clip
- Generates suggested hashtags for social media sharing

## How It Works

1. **Video Input**: User uploads a video file or provides a YouTube URL
2. **Processing**:
   - For YouTube: Video is downloaded using yt-dlp (ensure you have rights to download the content)
   - For both: FFmpeg scans the full video at one low-resolution frame per second and in quarter-second audio windows to reduce analysis overhead while retaining audio peak timing
   - Candidate 29-second windows are ranked by sustained activity and short peaks; clips are centered around detected peaks where possible, and overlapping or weak candidates are discarded
   - A maximum of four distinct highlights are created. If none stand out, the app returns no clips instead of splitting the video to fill a quota.
3. **Output**: 
   - 4 video clips available for download
   - Suggested hashtags

## Installation & Setup

### Prerequisites

- Python 3.7+ installed
- FFmpeg installed and available in PATH (used for video processing)
- Internet connection (for downloading dependencies and YouTube videos)

### Step-by-Step Instructions

1. **Navigate to the project directory**:
   ```bash
   cd C:\Users\Sandeep Suresh\video_clip_generator
   ```

2. **Install Python dependencies**:
   ```bash
   cd backend
   pip install -r requirements.txt
   ```

3. **Start the Flask server**:
   ```bash
   python app.py
   ```
   You should see output indicating the server is running, typically:
   ```
   * Running on http://0.0.0.0:5000/ (Press CTRL+C to quit)
   ```

4. **Open the application in your web browser**:
   - Open your preferred browser (Chrome, Firefox, Edge, Safari)
   - Navigate to: `http://localhost:5000`
   - The application should load and be ready for use

## Usage

1. **Select Input Method**:
   - Click the "Upload Video" tab to upload a local video file
   - Click the "YouTube URL" tab to paste a YouTube link

2. **Process the Video**:
   - For upload: Click "Choose File" and select a video from your computer
   - For YouTube: Paste a valid YouTube URL into the input field
   - Click the "Analyze Video" button

3. **Wait for Processing**:
   - A loading spinner will appear while the video is being processed
   - Processing time depends on video length and your computer's performance

4. **Retrieve Results**:
   - Once processing completes, you'll see:
     - Up to 4 video clip previews with timestamps and download buttons
     - An inferred category when the title or YouTube metadata provides a useful clue
     - Suggested hashtags
   - Click any "Download Clip" button to save that clip to your computer
   - Copy the hashtags for use when sharing your clips

## Important Notes

### YouTube Processing
- The application uses `yt-dlp` to download YouTube videos
- **Please ensure you have the right to download and process any YouTube content**
- Only download videos that you own, have permission to use, or are in the public domain
- Respect copyright laws and YouTube's Terms of Service
- YouTube may require sign-in or reject automated access. This app does not accept browser cookies; for a video you own or are authorized to process, upload the source video file instead.

### Video Processing
- Videos shorter than 29 seconds cannot produce a clip.
- Highlight scores are heuristic activity indicators based on audio level and frame-to-frame motion. They are not YouTube trend predictions or semantic judgments of what viewers will find interesting.
- Category labels are inferred from the upload filename or YouTube title/tags; unclear content is labeled "Unclassified." The app does not upload video content to a third-party AI service.
- Audio/visual activity can help surface action-heavy moments, but it does not understand the exact meaning of a scene (for example, whether a game move is a winning shot).

### File Management
- Uploaded and processed videos are stored in the `backend/uploads` directory
- Generated clips are stored in the `backend/clips` directory
- These directories are automatically created when the application starts
- Consider periodically cleaning these directories to free up disk space

## Troubleshooting

### Common Issues

1. **"FFmpeg not found" error**:
   - Ensure FFmpeg is installed and in your system's PATH
   - Download FFmpeg from: https://ffmpeg.org/download.html
   - After installation, restart your command prompt/terminal and try again

2. **Port 5000 already in use**:
   - Another application is using port 5000
   - Either stop the other application or change the port in `app.py` (look for `port=5000`)

3. **YouTube download fails**:
   - Check your internet connection
   - Verify the YouTube URL is valid and accessible
   - Some videos may have restrictions preventing download
   - Try a different YouTube video to test

4. **Video upload fails**:
   - Ensure your video file is in a supported format (MP4, WebM, OGG, MOV, AVI)
   - File size must be under 100MB
   - Check browser console for specific error messages (F12 → Console tab)

## Project Structure

```
video_clip_generator/
├── backend/
│   ├── app.py              # Main Flask application
│   ├── requirements.txt    # Python dependencies
│   ├── uploads/            # Uploaded videos (created automatically)
│   └── clips/              # Generated video clips (created automatically)
├── frontend/
│   ├── index.html          # Main HTML page
│   ├── style.css           # Styling
│   └── script.js           # Frontend logic
└── README.md               # This file
```

## Future Enhancements

- Implement actual highlight detection using machine learning/models
- Allow users to select clip start times and durations
- Improve hashtag suggestions
- Improve UI with progress bars and more detailed feedback
- Add user accounts and history
- Deploy to cloud platforms (Heroku, AWS, etc.)

## Support

If you encounter issues or have questions, please check:
1. Browser console for JavaScript errors (F12 → Console)
2. Server terminal for Python error messages
3. This README for common solutions
4. Ensure all prerequisites are properly installed

Enjoy creating your video highlights!