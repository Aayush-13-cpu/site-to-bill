# Odoo, unchanged, plus what reads a scanned BOQ: Tesseract (text), Poppler (PDF pages) and OpenCV (table lines).
FROM odoo:19.0
USER root
RUN apt-get update -qq \
 && apt-get install -y -qq --no-install-recommends tesseract-ocr poppler-utils python3-pip python3-numpy \
 && pip install -q --no-cache-dir --no-deps --break-system-packages opencv-python-headless==4.10.0.84 \
 && apt-get purge -y -qq python3-pip && rm -rf /var/lib/apt/lists/*
USER odoo
