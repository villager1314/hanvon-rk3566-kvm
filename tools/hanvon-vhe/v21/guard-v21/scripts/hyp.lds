SECTIONS
{
  .hyp.idmap.text : ALIGN(4096) {
    __hyp_idmap_text_start = .;
    KEEP(*(.hyp.idmap.text))
    __hyp_idmap_text_end = .;
  }
  .hyp.text : ALIGN(4096) {
    __hyp_text_start = .;
    KEEP(*(.hyp.text))
    . = ALIGN(8);
    __start___kvm_ex_table = .;
    KEEP(*(__kvm_ex_table))
    __stop___kvm_ex_table = .;
    __hyp_text_end = .;
  }
}
ASSERT(SIZEOF(.hyp.idmap.text) > 0 && SIZEOF(.hyp.idmap.text) <= 4096, "invalid HYP idmap")
ASSERT(__stop___kvm_ex_table > __start___kvm_ex_table, "missing exception table")
