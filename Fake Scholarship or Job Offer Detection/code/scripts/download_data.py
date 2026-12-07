"""Downloads the public EMSCAD fake-job-postings dataset (CC0) into data/.

Source: Employment Scam Aegean Dataset (University of the Aegean), as mirrored in
https://github.com/FelixLuciano/Fake-JobPosting-Prediction (also on Kaggle:
shivamb/real-or-fake-fake-jobposting-prediction).
"""
import os
import sys
import urllib.request

URL = ("https://raw.githubusercontent.com/FelixLuciano/Fake-JobPosting-Prediction/main/"
       "src/dataset/fake_job_postings.csv")
DEST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "fake_job_postings.csv")

if os.path.exists(DEST):
    print("Already present:", DEST)
    sys.exit(0)
os.makedirs(os.path.dirname(DEST), exist_ok=True)
print("Downloading EMSCAD (~50 MB) ...")
urllib.request.urlretrieve(URL, DEST)
print("Saved to", DEST)
