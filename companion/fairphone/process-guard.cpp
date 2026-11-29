// Bound child lifetime to its owner; optional passive capture needs a live lease.
#include <cerrno>
#include <chrono>
#include <csignal>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <poll.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <unistd.h>

static volatile sig_atomic_t stopping=0;
static void stop(int){stopping=1;}
static uint64_t nowNs(){
    return std::chrono::duration_cast<std::chrono::nanoseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
}
static void reap(pid_t child){
    kill(child,SIGTERM);
    // Stay within the voice owner's short teardown budget, then fail closed.
    for(int i=0;i<15;++i){
        pid_t result=waitpid(child,nullptr,WNOHANG);
        if(result==child||(result<0&&errno==ECHILD))return;
        usleep(1000);
    }
    kill(child,SIGKILL);
    while(waitpid(child,nullptr,0)<0&&errno==EINTR){}
}
static int leased(char** arguments){
    signal(SIGTERM,stop);signal(SIGINT,stop);signal(SIGHUP,stop);
    uint64_t deadline=nowNs()+500000000;pid_t child=0;
    unsigned char packet[8];size_t received=0;
    while(!stopping&&nowNs()<deadline){
        if(child){
            int status=0;
            if(waitpid(child,&status,WNOHANG)==child)
                return WIFEXITED(status)?WEXITSTATUS(status):128+WTERMSIG(status);
        }
        pollfd descriptor{STDIN_FILENO,POLLIN,0};
        int ready=poll(&descriptor,1,10);
        if(ready<0){if(errno==EINTR)continue;break;}
        if(!ready)continue;
        ssize_t count=read(STDIN_FILENO,packet+received,sizeof(packet)-received);
        if(count<=0){if(count<0&&errno==EINTR)continue;break;}
        received+=size_t(count);
        if(received!=sizeof(packet))continue;
        received=0;uint64_t grant=0;
        for(unsigned int i=0;i<8;++i)grant|=uint64_t(packet[i])<<(8*i);
        uint64_t now=nowNs();
        // Absolute monotonic deadlines cannot be refreshed by queued old grants.
        if(grant<=now||grant-now>750000000)break;
        deadline=grant;
        if(!child){
            pid_t owner=getpid();child=fork();
            if(child<0)return 1;
            if(!child){
                signal(SIGTERM,SIG_DFL);signal(SIGINT,SIG_DFL);signal(SIGHUP,SIG_DFL);
                if(prctl(PR_SET_PDEATHSIG,SIGKILL)<0||getppid()!=owner)_exit(1);
                int silence=open("/dev/null",O_RDONLY);
                if(silence<0||dup2(silence,STDIN_FILENO)<0)_exit(1);
                if(silence!=STDIN_FILENO)close(silence);
                execvp(arguments[0],arguments);perror("exec");_exit(1);
            }
        }
    }
    if(child)reap(child);
    return 124;
}
int main(int argc,char** argv) {
    if(argc<2)return 2;
    pid_t parent=getppid();
    if(prctl(PR_SET_PDEATHSIG,SIGTERM)<0){perror("parent-death signal");return 1;}
    if(getppid()!=parent)return 1;
    if(!strcmp(argv[1],"--lease-stdin"))return argc<3?2:leased(argv+2);
    execvp(argv[1],argv+1);
    perror("exec");return 1;
}
