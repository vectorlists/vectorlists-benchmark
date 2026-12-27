"""Both halves in one folder, to load each server once.   python join_lists.py <tune folder> <test folder> <out folder>   The programs that time are then given the tune or the test folder."""
import sys, os, shutil, numpy as np
A, B, O = sys.argv[1:4]; os.makedirs(O, exist_ok=True); z = {}
for f in (A, B):
    m = np.load(f + '/members.npz'); assert not set(z) & set(m.files), 'the same list number in both halves'; z.update({k: m[k] for k in m.files})
np.savez(O + '/members.npz', **z); np.save(O + '/asked.npy', np.concatenate([np.load(f + '/asked.npy') for f in (A, B)])); shutil.copy(A + '/info.json', O)
for f in ('vectors.npy', 'questions.npy'):
    if not os.path.exists(O + '/' + f): os.symlink(os.path.realpath(A + '/' + f), O + '/' + f)
print(len(z), 'lists,', sum(map(len, z.values())), 'memberships')
