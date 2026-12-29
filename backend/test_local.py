import subprocess
import time
import sys
import os
import requests
import json

def is_port_in_use(port):
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('localhost', port)) == 0

def start_server():
    proc = subprocess.Popen([sys.executable, 'app.py'],
                            stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    return proc

def wait_for_server(port, timeout=30):
    start = time.time()
    while time.time() - start < timeout:
        if is_port_in_use(port):
            try:
                response = requests.get(f'http://localhost:{port}', timeout=2)
                if response.status_code == 200:
                    return True
            except:
                pass
        time.sleep(0.5)
    return False

def test_upload():
    # Create a test video file using FFmpeg
    test_video = 'test_input.mp4'
    # Generate a 2-second black video with audio
    cmd = [
        'ffmpeg',
        '-f', 'lavfi',
        '-i', 'color=c=black:s=640x360:d=2',
        '-f', 'lavfi',
        '-i', 'sine=frequency=440:duration=2',
        '-c:v', 'libx264',
        '-c:a', 'aac',
        '-shortest',
        test_video
    ]
    print(f"Generating test video: {' '.join(cmd)}")
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Failed to generate test video: {result.stderr}")
        return False
    print("Test video generated.")

    # Upload the video
    url = 'http://localhost:5000/upload'
    with open(test_video, 'rb') as f:
        files = {'video': f}
        try:
            resp = requests.post(url, files=files, timeout=30)
        except requests.exceptions.RequestException as e:
            print(f"Upload request failed: {e}")
            return False

    print(f"Upload response status: {resp.status_code}")
    try:
        data = resp.json()
        print(f"Upload response body: {json.dumps(data, indent=2)}")
    except:
        print(f"Upload response text: {resp.text}")
        return False

    if resp.status_code == 200 and 'clips' in data:
        print("SUCCESS: Local upload and processing worked!")
        # Clean up test video
        try:
            os.remove(test_video)
        except:
            pass
        return True
    else:
        print("FAILED: Local upload did not return expected result.")
        # Clean up test video
        try:
            os.remove(test_video)
        except:
            pass
        return False

def main():
    port = 5000
    server_proc = None
    try:
        if not is_port_in_use(port):
            print("Starting Flask server...")
            server_proc = start_server()
            if not wait_for_server(port, timeout=30):
                print("ERROR: Server did not start within 30 seconds")
                if server_proc:
                    server_proc.terminate()
                return 1
            print("Server is ready.")
        else:
            print("Server already running on port 5000.")

        success = test_upload()
        return 0 if success else 1

    except Exception as e:
        print(f"Unexpected error: {e}")
        return 1
    finally:
        if server_proc:
            print("Stopping test server...")
            server_proc.terminate()
            server_proc.wait(timeout=5)

if __name__ == '__main__':
    sys.exit(main())