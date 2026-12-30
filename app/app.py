import io
import os
import uuid

import boto3
from botocore.exceptions import ClientError
from flask import Flask, request, send_file, send_from_directory
from PIL import Image, ImageOps, UnidentifiedImageError

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

# If BUCKET_NAME is set, photos go to S3. If not, they are saved on this computer.
BUCKET = os.environ.get("BUCKET_NAME")
s3 = boto3.client("s3") if BUCKET else None

os.makedirs("originals", exist_ok=True)
os.makedirs("resized", exist_ok=True)

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FYP Photo Resize App</title>
<style>
* { box-sizing: border-box; margin: 0; }
body { min-height: 100vh; padding: 40px 16px; color: #fff; text-align: center;
  font-family: -apple-system, Arial, sans-serif;
  background: linear-gradient(-45deg, #0f2027, #203a63, #3a1c71, #0b486b);
  background-size: 400% 400%; animation: flow 12s ease infinite; }
@keyframes flow { 50% { background-position: 100% 50%; } }
@keyframes rise { from { opacity: 0; transform: translateY(30px); } }
@keyframes spin { to { transform: rotate(360deg); } }
h1 { font-size: 34px; animation: rise .7s both; }
p { opacity: .8; margin-top: 8px; }
.card { max-width: 620px; margin: 28px auto; padding: 28px; border-radius: 20px;
  background: rgba(255,255,255,.1); backdrop-filter: blur(12px);
  border: 1px solid rgba(255,255,255,.2); animation: rise .9s both; }
.drop { display: block; padding: 40px 20px; border: 2px dashed #8fd3ff;
  border-radius: 14px; cursor: pointer; transition: .3s; }
.drop:hover, .drop.over { background: rgba(143,211,255,.15); transform: scale(1.02); }
input { display: none; }
button { margin-top: 20px; padding: 14px 34px; border: 0; border-radius: 30px;
  font-size: 16px; font-weight: bold; color: #fff; cursor: pointer;
  background: linear-gradient(90deg, #00b4db, #7b2ff7); transition: .3s; }
button:hover { transform: translateY(-3px); box-shadow: 0 10px 25px rgba(0,0,0,.4); }
.loader { display: none; width: 34px; height: 34px; margin: 18px auto 0;
  border: 4px solid rgba(255,255,255,.3); border-top-color: #fff;
  border-radius: 50%; animation: spin .8s linear infinite; }
img { max-width: 100%; max-height: 420px; margin-top: 16px; border-radius: 12px; }
a { display: inline-block; margin-top: 14px; color: #8fd3ff; }
</style>
</head>
<body>
<h1>Photo Resize App</h1>
<p>Multi-Cloud Benchmarking Platform: sample workload</p>

<form class="card" method="post" action="/upload" enctype="multipart/form-data">
  <label class="drop" id="drop">
    <span id="name">Click or drag a JPG or PNG photo here</span>
    <input type="file" name="photo" id="file" accept="image/jpeg,image/png">
  </label>
  <button type="submit">Upload and resize</button>
  <div class="loader" id="loader"></div>
</form>

<!--RESULT-->

<script>
const drop = document.getElementById("drop");
const file = document.getElementById("file");
const label = document.getElementById("name");
const show = () => {
  label.textContent = file.files[0] ? file.files[0].name : "Click or drag a JPG or PNG photo here";
};
file.onchange = show;
drop.ondragover = e => { e.preventDefault(); drop.classList.add("over"); };
drop.ondragleave = () => drop.classList.remove("over");
drop.ondrop = e => {
  e.preventDefault();
  drop.classList.remove("over");
  file.files = e.dataTransfer.files;
  show();
};
document.querySelector("form").onsubmit = e => {
  if (!file.files.length) { e.preventDefault(); label.textContent = "Please choose a photo first"; return; }
  document.getElementById("loader").style.display = "block";
};
</script>
</body>
</html>"""


def save(key, data, content_type):
    if BUCKET:
        s3.put_object(Bucket=BUCKET, Key=key, Body=data, ContentType=content_type)
    else:
        with open(key, "wb") as f:
            f.write(data)


@app.get("/")
def home():
    return PAGE


@app.post("/upload")
def upload():
    photo = request.files.get("photo")
    if not photo or not photo.filename:
        return "No photo selected", 400

    photo.stream.seek(0, os.SEEK_END)
    before = photo.stream.tell() / 1024
    photo.stream.seek(0)

    try:
        image = Image.open(photo.stream)
        image = ImageOps.exif_transpose(image).convert("RGB")
    except (UnidentifiedImageError, OSError):
        return "This file is not a supported image", 400

    name = uuid.uuid4().hex
    original = io.BytesIO()
    image.save(original, "JPEG", quality=95)
    save(f"originals/{name}.jpg", original.getvalue(), "image/jpeg")

    image.thumbnail((800, 800))
    small = io.BytesIO()
    image.save(small, "WEBP", quality=80)
    save(f"resized/{name}.webp", small.getvalue(), "image/webp")
    after = len(small.getvalue()) / 1024

    result = f"""
    <div class="card">
      <h2>Done!</h2>
      <p>Original: {before:.0f} KB &rarr; Resized: {after:.0f} KB</p>
      <img src="/resized/{name}.webp" alt="Resized photo">
      <br><a href="/resized/{name}.webp" download>Download photo</a>
    </div>"""
    return PAGE.replace("<!--RESULT-->", result)


@app.get("/resized/<filename>")
def resized(filename):
    if not BUCKET:
        return send_from_directory("resized", filename)
    try:
        item = s3.get_object(Bucket=BUCKET, Key=f"resized/{filename}")
    except ClientError as error:
        if error.response["Error"]["Code"] == "NoSuchKey":
            return "Photo not found", 404
        raise
    return send_file(io.BytesIO(item["Body"].read()), mimetype="image/webp")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5001)
