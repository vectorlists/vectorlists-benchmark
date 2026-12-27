"""The reviews (MoReVec, medium pack) from the authors' HDF5 files to a prepared folder.   python -I prepare_reviews.py <folder with datasets/, filters/, queries/> <prepared folder>
The files are linked from arXiv 2602.11443 (CC BY-NC 4.0: credit, no commercial use). Writes the vectors, questions, 23 development lists and exact answers, and checks 1,400 of the answers the authors published."""
import sys, os, subprocess
H = os.path.dirname(os.path.abspath(__file__)) + "/../../13-paper-tests/pilot-morevec/"; src, out = sys.argv[1:3]; os.makedirs(out, exist_ok=True)
subprocess.run([sys.executable, "-I", H + "convert.py", src, out], check=True); subprocess.run([sys.executable, "-I", H + "questions.py", out], check=True)
if not os.path.exists(out + "/vectors.npy"): os.symlink("reviews.npy", out + "/vectors.npy")
