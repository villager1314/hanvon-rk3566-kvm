import os,subprocess,re
for d in ['port','nativecheck']:
 raw=subprocess.check_output([os.environ['CROSS_COMPILE']+'readelf','--debug-dump=info',d+'/v/kvm_main.o'],text=True)
 print(d)
 for st in ['task_struct','mm_struct','kvm','kvm_vcpu']:
  m=re.search(r'DW_AT_name .*: '+st+r'\n[^\n]*DW_AT_byte_size\s+: (\d+)',raw)
  print(st,m[1])
  if st=='task_struct':
   end=raw.index(' <1><',m.end())
   for f in ['mm','active_mm','pid','thread']:
    for x in raw[m.end():end].split('DW_TAG_member'):
     if re.search(r'DW_AT_name\s+: (?:.*: )?'+f+r'\n',x):
      print(f,re.search(r'DW_AT_data_member_location:\s+(\d+)',x)[1]);break
