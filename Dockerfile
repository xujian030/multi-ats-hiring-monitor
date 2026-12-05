# Lightweight Python 3.12 image for browserless, proxy-free Apify Actor
FROM apify/actor-python:3.12

# Copy requirements first for better Docker layer caching
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy Actor source code
COPY . ./

# Run the Actor
CMD ["python3", "-m", "src.main"]
