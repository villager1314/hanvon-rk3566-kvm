"""Extend the existing C shim in memory without modifying the Guard snapshot."""
from pathlib import Path
test=Path(__file__).resolve().parents[2]/'guard-v21/scripts/test-v2.py'
source=test.read_text()
anchor='    vm.mm=other.mm=&vm;'
assert source.count(anchor)==1
extra=r'''
    assert(rk_budget_mib==2048 && !rk_create(&vm,4096,2049UL*256) && !rk_pages);
    const unsigned sizes[]={1024,1920,2048,3838};
    for (unsigned k=0;k<4;k++) {
        unsigned mb=sizes[k];
        if(mb>1920) rk_budget_mib=mb+128;
        struct rk_ram *objects[3];
        unsigned long start=0x200000;
        for(int i=0;i<3;i++){
            unsigned long bytes=(i?64UL:mb)<<20;
            v=(struct vm_area_struct){.vm_start=start,.vm_end=start+bytes,
                .vm_flags=VM_READ|VM_WRITE|VM_SHARED,.vm_mm=vm.mm};
            assert(!rk_mmap(&file,&v) && !live);
            objects[i]=v.vm_private_data;
            start+=bytes+0x200000;
        }
        assert(rk_pages==(mb+128UL)*256);
        if(mb==3838) assert(!rk_create(&vm,start,1) && rk_pages==RK_LIMIT);
        for(int i=0;i<3;i++){
            struct rk_ram *r=objects[i];
            assert(!r->pages[0] && !r->pages[r->count-1]);
            assert(rk_resolve(r,0,true) && rk_resolve(r,r->count-1,true));
            assert(rk_resolve(r,0,true)==r->pages[0]);
            assert(!rk_resolve(r,r->count,true));
            assert(live==2*(i+1));
        }
        for(int i=0;i<3;i++){
            v.vm_private_data=objects[i];
            v.vm_start=objects[i]->start;v.vm_end=objects[i]->end;
            rk_close(&v);
        }
        assert(!live && !rk_pages);
        printf("PASS %u MiB + 2 x 64 MiB: live pages 0 -> 6 -> 0\n",mb);
    }
    rk_budget_mib=9999;
    assert(RK_LIMIT==3966UL*256);
    rk_budget_mib=2048;
'''
exec(compile(source.replace(anchor,anchor+extra),str(test),'exec'),{'__file__':str(test)})
