set -eu
make O=out M=$PWD/port -j8 modules >build.log 2>&1 || { head -20 build.log; exit 1; }
export LC_ALL=C
${CROSS_COMPILE}nm -u port/kvm.ko | awk '{print $NF}'|sort -u >imports-stock.txt
awk '{print $2}' out/Module.symvers |sort -u >exports-stock.txt
comm -23 imports-stock.txt exports-stock.txt >unresolved-stock.txt
grep 'undefined!' build.log |cut -d'"' -f2|sort -u >modpost.txt
diff -u modpost.txt unresolved-stock.txt
wc -l imports-stock.txt unresolved-stock.txt
