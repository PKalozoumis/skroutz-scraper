#An application password is required
#See:
#   https://developer.wordpress.org/rest-api/using-the-rest-api/authentication/
#   https://wordpress.stackexchange.com/questions/383244/application-passwords-not-working-on-localhost
#
#Additionally:
#   https://developer.wordpress.org/rest-api/reference/media/#create-a-media-item
#   https://rudrastyh.com/wordpress/upload-featured-image-rest-api.html#rest-api-errors
#   



import requests
from dotenv import load_dotenv
import os
import sys

load_dotenv("credentials.env")

endpoint = "/wp-json/wp/v2/media"

url = os.getenv('WP_URL') + endpoint

username = os.getenv('WP_USER')
app_password = os.getenv('WP_PASSWORD')
auth = (username, app_password)

for dir, subdirs, files in os.walk("../result"):
    for file in files:
        if file.endswith("jpg"):
            image_path = os.path.join(dir, file)

            with open(image_path, "rb") as img:
                files = {
                    'file': (image_path, img, "image/jpeg")
                }

                headers = {
                    'Content-Disposition': f'attachment; filename={file}',
                    'Content-Type': 'image/jpeg'
                }

                # Make the request to upload the image
                response = requests.post(url, auth=auth, data=img, headers=headers)

                # Check if the upload was successful
                if response.status_code == 201:
                    print(f"Image {file} uploaded successfully!")
                    image_data = response.json()
                    print(f"Image URL: {image_data['source_url']}")
                else:
                    print(f"Failed to upload image {file}: {response.status_code}")
                    print(response.json())