set -eu
test ! -e port || { echo 'Use a fresh disposable checkout'; exit 1; }
echo 'e7a744a4499f537434fadf0e192e52ba36c6340b6aadf8ca7475ed985dacc3cc  out/Module.symvers' |sha256sum -c -
bash prep.sh
bash compat.sh
bash gic3.sh
bash helpers.sh
bash rkhost.sh
python3 armcompat.py
python3 features.py
python3 eagerfp.py
python3 vhe.py
python3 window.py
python3 a55.py
python3 final3.py
python3 ram.py
patch --batch --fuzz=0 -p1 < guard.patch
# Cumulative V1 -> V2.1 delta, including private shmem rejection.
patch --batch --fuzz=0 -p1 < guard-v2.patch
python3 test-v2.py
bash stock-build.sh
diff -u expected.txt unresolved-stock.txt
