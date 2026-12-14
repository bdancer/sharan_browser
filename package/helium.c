// /usr/bin/helium. Sailjail starts programs, not scripts.
#include <stdio.h>
#include <unistd.h>

int main(int argc, char** argv) {
  (void)argc;
  argv[0] = "/usr/lib/helium/helium.sh";
  execv(argv[0], argv);
  perror(argv[0]);
  return 127;
}
