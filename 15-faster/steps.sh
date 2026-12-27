#!/bin/sh
# What each step of the layout buys, arXiv, 10 answers: one system per step, each with the step before it kept.  Short passes in random order (passes.py), so all
# steps see the same machine.  Two settings per step, so that steps can be read at equal accuracy.  Tuned on the development questions.
#   sh steps.sh <repeats>
#   flat:R             the list packed, read whole, one member at a time (design O5 of round one)
#   3000000:R:112:f    the same members in blocks of 32, still read whole, one C call
#   B:R:112:f          only the nearest of 16,384 shared groups, until they hold B members
#   ...arxiv16ks       a second copy of each member in lists of a tenth of the rows and more
#   fA                 chunks found by stored address
#   fAE3 / fAE2        ranking stops at the lower bound
#   fAE3V / fAE2V      8-bit copy of the lists of up to 5,000 members
cd "$(dirname "$0")"
S=$WORK; one=arxiv16k; two=arxiv16ks
$S/venv_more/bin/python -I passes.py arxiv $S/r1/arxiv results/steps-arxiv.npz $1 \
  flat:100 flat:300 ours:3000000:100:112:f:c:$one ours:3000000:300:112:f:c:$one ours:16000:300:112:f:c:$one ours:48000:300:112:f:c:$one ours:12000:200:112:f:c:$two ours:16000:300:112:f:c:$two \
  ours:12000:200:112:fA:c:$two ours:16000:300:112:fA:c:$two ours:12000:200:112:fAE2:c:$two ours:16000:300:112:fAE3:c:$two ours:12000:200:112:fAE2V:c:$two ours:16000:300:112:fAE3V:c:$two > results/steps-arxiv.txt 2>&1
