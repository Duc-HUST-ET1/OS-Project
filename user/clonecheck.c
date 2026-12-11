#include "kernel/types.h"
#include "kernel/stat.h"
#include "user.h"

static void
clonecheck_worker(void *arg)
{
  (void)arg;
  thread_exit_sys(0x123456789abcdef0ULL);
}

int
main(void)
{
  char *stack;
  uint64 child_sp;
  int tid, joined;
  uint64 retval = 0;

  stack = malloc(4096);
  if (stack == 0) {
    printf("clonecheck: FAIL (stack allocation)\n");
    exit(1);
  }

  // Leave room below the initial SP for the child's downward-growing stack.
  child_sp = ((uint64)stack + 2048) & ~((uint64)15);
  tid = clone(clonecheck_worker, 0, (void *)child_sp);
  if (tid < 0) {
    printf("clonecheck: FAIL (clone returned %d)\n", tid);
    free(stack);
    exit(1);
  }
  joined = join(tid, &retval);
  if (joined != tid || retval != 0x123456789abcdef0ULL) {
    printf("clonecheck: FAIL (join returned %d, expected %d; retval=%p)\n",
           joined, tid, (void *)retval);
    free(stack);
    exit(1);
  }

  free(stack);
  printf("clonecheck: PASS (worker ran and exact TID %d joined, retval=%p)\n",
         tid, (void *)retval);
  exit(0);
}
