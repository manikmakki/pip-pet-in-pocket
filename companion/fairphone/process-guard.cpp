// Ensure audio capture/playback cannot outlive the service that started it.
#include <csignal>
#include <cstdio>
#include <sys/prctl.h>
#include <unistd.h>

int main(int argc,char** argv) {
    if(argc<2)return 2;
    pid_t parent=getppid();
    if(prctl(PR_SET_PDEATHSIG,SIGTERM)<0){perror("parent-death signal");return 1;}
    if(getppid()!=parent)return 1;
    execvp(argv[1],argv+1);
    perror("exec");return 1;
}
