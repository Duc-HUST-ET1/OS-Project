#include "kernel/types.h"
#include "kernel/stat.h"
#include "kernel/fcntl.h"
#include "user/user.h"

// Stress xv6 logging system by having several processes writing
// concurrently to their own file (e.g., logstress f1 f2 f3 f4)

#define BUFSZ 2000

char buf[BUFSZ];

int
main(int argc, char **argv)
{
  int fd, n;
  enum { N = 250, SZ = sizeof(buf) };
  int crash_mode = argc > 1 && strcmp(argv[1], "--crash") == 0;
  int first = crash_mode ? 2 : 1;
  int readyfd[2], startfd[2];

  if (argc <= first) {
    fprintf(2, "usage: logstress [--crash] file...\n");
    exit(1);
  }
  if (crash_mode && (pipe(readyfd) < 0 || pipe(startfd) < 0)) {
    fprintf(2, "logstress: startup pipe failed\n");
    exit(1);
  }

  for (int i = first; i < argc; i++) {
    int pid1 = fork();
    if (pid1 < 0) {
      printf("%s: fork failed\n", argv[0]);
      exit(1);
    }
    if (pid1 == 0) {
      if (crash_mode) {
        close(readyfd[0]);
        close(startfd[1]);
      }
      fd = open(argv[i], O_CREATE | O_RDWR);
      if (fd < 0) {
        printf("%s: create %s failed\n", argv[0], argv[i]);
        exit(1);
      }
      memset(buf, '0' + i - first + 1, SZ);
      int ready = 0;
      for (int round = 0; crash_mode || round < N;) {
        if ((n = write(fd, buf, SZ)) != SZ) {
          printf("write failed %d\n", n);
          exit(1);
        }
        if (!crash_mode) {
          round++;
          continue;
        }
        close(fd);
        if (!ready) {
          if (write(readyfd[1], "r", 1) != 1)
            exit(1);
          close(readyfd[1]);
          // Quiesce every writer until the parent has synced initial data.
          // Rewriting immediately could keep sync() waiting for a commit.
          char start;
          if (read(startfd[0], &start, 1) != 1) {
            fprintf(2, "logstress: start barrier failed\n");
            exit(1);
          }
          close(startfd[0]);
          ready = 1;
        }
        // Reopening resets the offset: keep writes active without filling fs.img.
        fd = open(argv[i], O_RDWR);
        if (fd < 0) {
          fprintf(2, "logstress: reopen %s failed\n", argv[i]);
          exit(1);
        }
      }
      close(fd);
      exit(0);
    }
  }
  if (crash_mode) {
    close(readyfd[1]);
    close(startfd[0]);
    char ready;
    for (int i = first; i < argc; i++) {
      if (read(readyfd[0], &ready, 1) != 1) {
        fprintf(2, "logstress: worker failed before ready\n");
        exit(1);
      }
    }
    close(readyfd[0]);
    printf("logstress: INITIALIZED workers=%d bytes=%d\n", argc - first, SZ);
    sync(); // All workers are blocked at START, so initial writes can commit.
    printf("logstress: SYNCED workers=%d bytes=%d\n", argc - first, SZ);
    for (int i = first; i < argc; i++) {
      if (write(startfd[1], "s", 1) != 1) {
        fprintf(2, "logstress: release barrier failed\n");
        exit(1);
      }
    }
    close(startfd[1]);
    printf("logstress: READY workers=%d bytes=%d\n", argc - first, SZ);
  }
  int xstatus;
  for (int i = first; i < argc; i++) {
    wait(&xstatus);
    if (xstatus != 0)
      exit(xstatus);
  }
  return 0;
}
