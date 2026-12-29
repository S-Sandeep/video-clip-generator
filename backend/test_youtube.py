import subprocess
import time
import sys
import json
import socket
from urllib.error import URLError

def is_port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('localhost', port)) == 0

def start_server():
    # Start the Flask server as a subprocess
    # We use the same Python interpreter
    proc = subprocess.Popen([sys.executable, 'app.py'],
                            stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    return proc

def wait_for_server(port, timeout=30):
    start = time.time()
    while time.time() - start < timeout:
        if is_port_in_use(port):
            # Try to see if the server is responding
            try:
                import requests
                response = requests.get(f'http://localhost:{port}', timeout=2)
                if response.status_code == 200:
                    return True
            except:
                pass
        time.sleep(0.5)
    return False

def test_youtube(url):
    import requests
    try:
        response = requests.post(
            f'http://localhost:5000/youtube',
            json={'url': url},
            timeout=120  # Increased timeout for YouTube download
        )
        return response.json(), response.status_code
    except requests.exceptions.RequestException as e:
        return {'error': str(e)}, 0

def main():
    # Try a few different test URLs
    test_urls = [
        "https://www.youtube.com/watch?v=Kmzekwee0dU",  # YouTube Audio Library?
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ",  # Rick Astley - Never Gonna Give You Up (for testing only)
        "https://www.youtube.com/watch?v=6v7g4G5QY8M"   # Original cat video
    ]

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

        # Test each URL until one works
        for test_url in test_urls:
            print(f"\nTesting YouTube URL: {test_url}")
            # Test YouTube processing
            print("Sending YouTube processing request...")
            result, status = test_youtube(test_url)
            print(f"Response status: {status}")
            if status == 200:
                print(f"Response body: {json.dumps(result, indent=2)}")
                if 'clips' in result:
                    print("\nSUCCESS: YouTube processing worked!")
                    print(f"Generated {len(result['clips'])} clips")
                    return 0
                else:
                    print("WARNING: YouTube processing returned 200 but no clips.")
            else:
                print(f"Response body: {json.dumps(result, indent=2)}")

        print("\nAll test URLs failed.")
        return 1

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