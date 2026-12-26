import os,subprocess,re,csv
from collections import defaultdict,Counter
def run(tool,*args):return subprocess.check_output([os.environ['CROSS_COMPILE']+tool,*args],text=True)
symbols=set(open('unresolved-stock.txt').read().split())
refs=defaultdict(set)
for line in run('readelf','-rW','port/kvm.ko').splitlines():
 if line.startswith('Relocation section'):section=line.split()[2][6:-1]
 fields=line.split()
 if len(fields)>4 and fields[4] in symbols and 'debug' not in section:
  refs[fields[4]].add((section,fields[2].replace('R_AARCH64_','')))
assert set(refs)==symbols
counts=Counter()
with open('relocations.csv','w',encoding='utf-8-sig') as f:
 w=csv.writer(f);w.writerow(['符号','分类','引用位置和重定位类型'])
 for name in sorted(refs):
  items=refs[name]
  kind='通知接口' if '_notifier_' in name else '普通调用' if all(t=='CALL26' for s,t in items) else '指令替换' if any(s=='.altinstructions' for s,t in items) else '数据、段边界或向量'
  counts[kind]+=1
  w.writerow([name,kind,' | '.join(s+' '+t for s,t in sorted(items))])
print(counts)
for path in ('out','ntest'):
 for obj in ['kernel/sched/core.o','mm/memory.o','kernel/fork.o']:
  names=sorted({l.split()[-1] for l in run('nm',path+'/'+obj).splitlines() if re.search(r' (?:__mmu_notifier_|preempt_notifier_)',l)})
  print(path,obj,', '.join(names) or 'none')
