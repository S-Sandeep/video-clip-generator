from app import app
import os

# Create a test client
client = app.test_client()

# Check if clips directory exists and has files
clips_dir = app.config['CLIP_FOLDER']
print(f"Clips directory: {clips_dir}")
print(f"Directory exists: {os.path.exists(clips_dir)}")

if os.path.exists(clips_dir):
    files = os.listdir(clips_dir)
    print(f"Number of clip files: {len(files)}")
    if len(files) > 0:
        # Test accessing the first clip file
        test_file = files[0]
        print(f"Testing access to: {test_file}")
        
        # Try to access the clip through the test client
        response = client.get(f'/clips/{test_file}')
        print(f"Response status: {response.status_code}")
        print(f"Response content type: {response.content_type}")
        print(f"Response content length: {len(response.data)} bytes")
        
        if response.status_code == 200:
            print("SUCCESS: Clip route is working correctly!")
        else:
            print(f"ERROR: Failed to access clip. Status code: {response.status_code}")
    else:
        print("No clip files found in directory")
else:
    print("Clips directory does not exist")
