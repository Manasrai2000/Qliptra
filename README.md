# Chapter Desk · pilot
Server directory is ~/qextract. Service listens on loopback. From the Mac on home Wi-Fi reconnect with
    ssh -NT -L 127.0.0.1:8732:127.0.0.1:8732 USER@SERVER
Open http://127.0.0.1:8732/ and keep SSH open. Use only trusted files and a private machine. There is no separate app login. Files and revision history remain in runs/.
Select one chapter at a time, plus optional key pages. One or two equal columns. Wait for processing before starting another job.
Review all lines, answer links, numbers, formulas and figures. Edit JSON directly. For new records use an empty ID. Copy source IDs from the page dropdown. For printed choices use an array of labels and set key_source to the printed line ID. For absent answers use null for both. Save edits before approval. Changed questions reset all approvals. Failed pages require a new run. ZIP includes XLSX, JSON and any manual crops.
## Server CLI
    cd ~/qextract
    env/bin/python qextract run book.pdf --pages 1-5 --key-pages 10
    env/bin/python qextract review RUN_ID
    env/bin/python qextract verify RUN_ID
    env/bin/python qextract export RUN_ID --mode review
    env/bin/python test.py
For a fresh install use Python venv, pip install -r requirements.txt, Tesseract with eng and hin, then waitress-serve --threads=1 --listen=127.0.0.1:8732 app:app. server.lock captures the tested Ubuntu environment.
