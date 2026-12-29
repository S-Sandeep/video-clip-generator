document.addEventListener('DOMContentLoaded', function() {
    const analyzeBtn = document.getElementById('analyzeBtn');
    const loading = document.getElementById('loading');
    const analysisTitle = document.getElementById('analysisTitle');
    const analysisMessage = document.getElementById('analysisMessage');
    const results = document.getElementById('results');
    const clipsContainer = document.getElementById('clipsContainer');
    const hashtagsText = document.getElementById('hashtagsText');
    const categoryText = document.getElementById('categoryText');
    const videoFileInput = document.getElementById('videoFile');
    const youtubeUrlInput = document.getElementById('youtubeUrl');
    const uploadTab = document.getElementById('upload-tab');
    const youtubeTab = document.getElementById('youtube-tab');

    analyzeBtn.addEventListener('click', function() {
        // Determine active tab
        const isUploadTabActive = uploadTab.classList.contains('active');
        const isYoutubeTabActive = youtubeTab.classList.contains('active');

        // Validation
        if (isUploadTabActive) {
            const file = videoFileInput.files[0];
            if (!file) {
                alert('Please select a video file to upload.');
                return;
            }
            // Check file type (optional, but we can do client-side validation)
            const allowedTypes = ['video/mp4', 'video/webm', 'video/ogg'];
            if (!allowedTypes.includes(file.type)) {
                alert('Please select a valid video file (MP4, WebM, OGG).');
                return;
            }
            // Upload the file
            uploadFile(file);
        } else if (isYoutubeTabActive) {
            const url = youtubeUrlInput.value.trim();
            if (!url) {
                alert('Please enter a YouTube URL.');
                return;
            }
            // Process YouTube URL
            processYouTube(url);
        } else {
            alert('Please select a tab.');
        }
    });

    function uploadFile(file) {
        showLoading('upload');
        const formData = new FormData();
        formData.append('video', file);

        fetch('/upload', {
            method: 'POST',
            body: formData
        })
        .then(parseApiResponse)
        .then(data => {
            hideLoading();
            displayResults(data);
        })
        .catch(error => {
            hideLoading();
            alert(`Error: ${error.message}`);
            console.error(error);
        });
    }

    function processYouTube(url) {
        showLoading('youtube');
        fetch('/youtube', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ url: url })
        })
        .then(parseApiResponse)
        .then(data => {
            hideLoading();
            displayResults(data);
        })
        .catch(error => {
            hideLoading();
            alert(`Error: ${error.message}`);
            console.error(error);
        });
    }

    function parseApiResponse(response) {
        return response.text().then(body => {
            let data;
            try {
                data = JSON.parse(body);
            } catch {
                const detail = body.trim().slice(0, 200);
                const suffix = detail ? `: ${detail}` : '';
                throw new Error(
                    `Server returned a non-JSON response (HTTP ${response.status})${suffix}`
                );
            }

            if (!response.ok) {
                throw new Error(data.error || `Request failed (HTTP ${response.status})`);
            }
            if (data.error) {
                throw new Error(data.error);
            }
            return data;
        });
    }

    function displayResults(data) {
        // Clear previous results
        clipsContainer.innerHTML = '';
        categoryText.textContent = `Inferred category: ${data.category || 'Unclassified'} (${data.categoryBasis || 'filename/title metadata'})`;

        if (!data.clips.length) {
            const message = document.createElement('p');
            message.className = 'text-muted';
            message.textContent = 'No distinct highlights were detected, so no clips were generated.';
            clipsContainer.appendChild(message);
        }

        // Create clip cards
        data.clips.forEach((clipUrl, index) => {
            const clipDiv = document.createElement('div');
            clipDiv.className = 'col-12 col-md-6';

            const cardDiv = document.createElement('div');
            cardDiv.className = 'card clip-card h-100';

            const trendingBadge = document.createElement('span');
            trendingBadge.className = 'trending-badge';
            trendingBadge.textContent = `HIGHLIGHT #${index + 1}`;
            cardDiv.appendChild(trendingBadge);

            // Create video element
            const video = document.createElement('video');
            video.controls = true;
            video.preload = 'metadata';
            video.src = clipUrl; // Relative URL from the same origin
            video.className = 'clip-video';

            // Create card body
            const cardBody = document.createElement('div');
            cardBody.className = 'card-body p-2';

            const cardTitle = document.createElement('h5');
            cardTitle.className = 'card-title';
            const startTime = (data.clipStartTimes || [])[index];
            const duration = (data.clipDurations || [])[index];
            const eventTime = (data.eventTimes || [])[index];
            cardTitle.textContent = startTime === undefined
                ? `Highlight ${index + 1}`
                : `Highlight ${index + 1} · ${formatTime(startTime)}–${formatTime(startTime + duration)}${eventTime === undefined ? '' : ` · peak ${formatTime(eventTime)}`}`;

            // Add trending score if available
            const viralScore = (data.viralScores || data.trendingScores || [])[index];
            if (viralScore !== undefined) {
                const trendingScore = document.createElement('p');
                trendingScore.className = 'trending-score';
                trendingScore.textContent = `Activity score: ${viralScore}/100`;
                cardBody.appendChild(trendingScore);
            }

            const downloadBtn = document.createElement('button');
            downloadBtn.className = 'btn btn-outline-primary btn-sm btn-download w-100';
            downloadBtn.textContent = 'Download Clip';
            downloadBtn.addEventListener('click', function(e) {
                e.preventDefault();
                // Create a download link
                const link = document.createElement('a');
                link.href = clipUrl; // Relative URL
                link.download = `clip_${index + 1}.mp4`;
                link.click();
            });

            cardBody.appendChild(cardTitle);
            cardBody.appendChild(downloadBtn);

            cardDiv.appendChild(video);
            cardDiv.appendChild(cardBody);

            clipDiv.appendChild(cardDiv);
            clipsContainer.appendChild(clipDiv);
        });

        // Set hashtags
        hashtagsText.textContent = data.hashtags || '#VideoHighlights #BestMoments';

        // Show results
        results.classList.remove('d-none');
    }

    function formatTime(seconds) {
        const minutes = Math.floor(seconds / 60);
        const remainingSeconds = Math.floor(seconds % 60);
        return `${minutes}:${String(remainingSeconds).padStart(2, '0')}`;
    }

    function showLoading(source) {
        analysisTitle.textContent = source === 'youtube'
            ? 'Getting your video ready'
            : 'Scanning the full video';
        analysisMessage.textContent = source === 'youtube'
            ? 'Preparing the YouTube source, then analyzing audio and visuals to find standout moments.'
            : 'Analyzing audio and visuals to find standout moments, then rendering your clips.';
        loading.classList.remove('d-none');
        results.classList.add('d-none');
        clipsContainer.innerHTML = '';
    }

    function hideLoading() {
        loading.classList.add('d-none');
    }

    // Listen for messages from Chrome extensions to prevent "Could not establish connection" errors
    if (window.chrome && window.chrome.runtime) {
        window.chrome.runtime.onMessage.addListener(function(request, sender, sendResponse) {
            // Log the message for debugging purposes (optional)
            console.log('Received message from Chrome extension:', request);

            // Respond to let the extension know we received the message
            // Customize this response based on what the extension expects
            sendResponse({status: 'ok', message: 'Message received'});
            return true; // Indicates we want to send a response asynchronously
        });
    }
});