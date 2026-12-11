#include "types.h"
#include "param.h"
#include "memlayout.h"
#include "riscv.h"
#include "spinlock.h"
#include "proc.h"
#include "defs.h"
#include "elf.h"
#include "addrspace.h"

static int loadseg(pde_t *, uint64, struct inode *, uint, uint);

// map ELF permissions to PTE permission bits.
int
flags2perm(int flags)
{
  int perm = 0;
  if (flags & 0x1)
    perm = PTE_X;
  if (flags & 0x2)
    perm |= PTE_W;
  return perm;
}

//
// the implementation of the exec() system call
//
int
kexec(char *path, char **argv)
{
  char *s, *last;
  int i, off;
  uint64 argc, sz = 0, sp, ustack[MAXARG], stackbase;
  struct elfhdr elf;
  struct inode *ip;
  struct proghdr ph;
  pagetable_t pagetable = 0, oldpagetable;
  struct proc *p = myproc();
  struct addrspace *old_as = p->as;
  struct addrspace *new_as = 0;
  int exec_reserved = 0;
  int op_active = 0;

  // Policy: exec is allowed only after sibling threads have been joined.
  // Reserve the group while checking so clone either publishes first (and is
  // observed here) or sees execing and fails before publication.
  if (old_as == 0)
    return -1;
  acquire(&old_as->group_lock);
  if (p->as != old_as || old_as->execing || old_as->exiting) {
    release(&old_as->group_lock);
    return -1;
  }
  acquire(&old_as->lock);
  int has_siblings = old_as->refcount > 1;
  release(&old_as->lock);
  if (has_siblings) {
    release(&old_as->group_lock);
    return -1;
  }
  old_as->execing = 1;
  exec_reserved = 1;
  release(&old_as->group_lock);

  begin_op();
  op_active = 1;

  // Open the executable file.
  if ((ip = namei(path)) == 0) {
    goto bad;
  }
  ilock(ip);

  // Read the ELF header.
  if (readi(ip, 0, (uint64)&elf, 0, sizeof(elf)) != sizeof(elf))
    goto bad;

  // Is this really an ELF file?
  if (elf.magic != ELF_MAGIC)
    goto bad;

  // New address space after exec always starts as single-threaded at slot 0.
  uint64 saved_tf_va = p->trapframe_va;
  p->trapframe_va = THREAD_TRAPFRAME(0);
  pagetable = proc_pagetable(p);
  p->trapframe_va = saved_tf_va;
  if (pagetable == 0)
    goto bad;

  // Load program into memory.
  for (i = 0, off = elf.phoff; i < elf.phnum; i++, off += sizeof(ph)) {
    if (readi(ip, 0, (uint64)&ph, off, sizeof(ph)) != sizeof(ph))
      goto bad;
    if (ph.type != ELF_PROG_LOAD)
      continue;
    if (ph.memsz < ph.filesz)
      goto bad;
    if (ph.vaddr + ph.memsz < ph.vaddr)
      goto bad;
    if (ph.vaddr % PGSIZE != 0)
      goto bad;
    uint64 sz1;
    if ((sz1 = uvmalloc(pagetable, sz, ph.vaddr + ph.memsz,
                        flags2perm(ph.flags))) == 0)
      goto bad;
    sz = sz1;
    if (loadseg(pagetable, ph.vaddr, ip, ph.off, ph.filesz) < 0)
      goto bad;
  }
  iunlockput(ip);
  end_op();
  op_active = 0;
  ip = 0;

  p = myproc();
  uint64 oldsz = p->sz;

  // Allocate some pages at the next page boundary.
  // Make the first inaccessible as a stack guard.
  // Use the rest as the user stack.
  sz = PGROUNDUP(sz);
  uint64 sz1;
  if ((sz1 = uvmalloc(pagetable, sz, sz + (USERSTACK + 1) * PGSIZE, PTE_W)) ==
      0)
    goto bad;
  sz = sz1;
  uvmclear(pagetable, sz - (USERSTACK + 1) * PGSIZE);
  sp = sz;
  stackbase = sp - USERSTACK * PGSIZE;

  // Copy argument strings into new stack, remember their
  // addresses in ustack[].
  for (argc = 0; argv[argc]; argc++) {
    sp -= strlen(argv[argc]) + 1;
    sp -= sp % 16; // riscv sp must be 16-byte aligned
    if (sp < stackbase)
      goto bad;
    if (copyout(pagetable, sz, sp, argv[argc], strlen(argv[argc]) + 1) < 0)
      goto bad;
    ustack[argc] = sp;
  }
  ustack[argc] = 0;

  // push a copy of ustack[], the array of argv[] pointers.
  sp -= (argc + 1) * sizeof(uint64);
  sp -= sp % 16;
  if (sp < stackbase)
    goto bad;
  if (copyout(pagetable, sz, sp, (char *)ustack, (argc + 1) * sizeof(uint64)) <
      0)
    goto bad;

  // a0 and a1 contain arguments to user main(argc, argv)
  // argc is returned via the system call return
  // value, which goes in a0.
  p->trapframe->a1 = sp;

  // Save program name for debugging.
  for (last = s = path; *s; s++)
    if (*s == '/')
      last = s + 1;
  safestrcpy(p->name, last, sizeof(p->name));

  // Commit to the user image via a fresh shared address-space descriptor.
  new_as = as_alloc();
  if (new_as == 0)
    goto bad;
  new_as->pagetable = pagetable;
  new_as->sz = sz;

  acquire(&old_as->group_lock);
  // A process-wide kill/exit may have closed the group after exec reserved
  // the address space but before this image commit. Do not let that stale
  // reservation replace the image after group shutdown has begun.
  if (p->as != old_as || !old_as->execing || old_as->exiting) {
    release(&old_as->group_lock);
    goto bad;
  }
  as_replace_on_exec(p, new_as);
  new_as = 0; // Ownership transferred to p by as_replace_on_exec().
  release(&old_as->group_lock);
  exec_reserved = 0;
  p->trapframe->epc = elf.entry; // initial program counter = ulib.c:start()
  p->trapframe->sp = sp;         // initial stack pointer
  (void)oldpagetable;
  (void)oldsz;
  return argc; // this ends up in a0, the first argument to main(argc, argv)

bad:
  if (new_as) {
    // This descriptor was allocated for the uncommitted image only. Release
    // it before freeing pagetable so as_alloc cannot observe a stale pointer.
    acquire(&new_as->group_lock);
    acquire(&new_as->lock);
    new_as->pagetable = 0;
    new_as->sz = 0;
    new_as->refcount = 0;
    new_as->tf_used_bitmap = 0;
    new_as->execing = 0;
    new_as->exiting = 0;
    new_as->valid = 0;
    release(&new_as->lock);
    release(&new_as->group_lock);
  }
  if (pagetable)
    proc_freepagetable(pagetable, sz, THREAD_TRAPFRAME(0));
  if (ip) {
    iunlockput(ip);
  }
  if (op_active)
    end_op();
  if (exec_reserved) {
    acquire(&old_as->group_lock);
    old_as->execing = 0;
    release(&old_as->group_lock);
  }
  return -1;
}

// Load an ELF program segment into pagetable at virtual address va.
// va must be page-aligned
// and the pages from va to va+sz must already be mapped.
// Returns 0 on success, -1 on failure.
static int
loadseg(pagetable_t pagetable, uint64 va, struct inode *ip, uint offset,
        uint sz)
{
  uint i, n;
  uint64 pa;

  for (i = 0; i < sz; i += PGSIZE) {
    pa = walkaddr(pagetable, va + i);
    if (pa == 0)
      panic("loadseg: address should exist");
    if (sz - i < PGSIZE)
      n = sz - i;
    else
      n = PGSIZE;
    if (readi(ip, 0, (uint64)pa, offset + i, n) != n)
      return -1;
  }

  return 0;
}
