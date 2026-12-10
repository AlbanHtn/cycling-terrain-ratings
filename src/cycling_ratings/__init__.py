import os

# The matrices are small: a process that opens one thread per core for them runs many times slower
# than with one. The limits are read when numpy is first imported, so they are set here.
for _name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_name, "1")
