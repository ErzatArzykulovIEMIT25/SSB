import requests
import io
from PIL import Image

# Create a small blank image
img = Image.new('RGB', (100, 100), color = 'red')
img_bytes = io.BytesIO()
img.save(img_bytes, format='JPEG')
img_bytes = img_bytes.getvalue()

url = 'https://study-snap-back-hmxs.vercel.app/upload/'
files = {'files': ('test.jpg', img_bytes, 'image/jpeg')}
data = {'difficulty': 'medium', 'num_cards': 2, 'is_demo': 'true'}

print("Sending request...")
response = requests.post(url, files=files, data=data)
print("Status:", response.status_code)
print("Headers:", response.headers)
print("Response:", response.text)
