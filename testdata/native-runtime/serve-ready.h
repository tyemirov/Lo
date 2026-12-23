#ifndef LO_TEST_SERVE_READY_H
#define LO_TEST_SERVE_READY_H
/* Wait for the serve command to report ready on its standard output.
 * A server accepts requests before its program finishes, and a signal in that
 * interval cancels the program instead of stopping the server. */
extern long read(int,void *,__SIZE_TYPE__);
extern int poll(void *,unsigned long,int);
extern int pipe(int *);

struct ReadyPoll{int descriptor;short events,revents;};
static int ready(int descriptor){
 char buffer[4096];__SIZE_TYPE__ size=0;
 for(unsigned attempt=0;attempt<500 && size<sizeof(buffer);++attempt){
  struct ReadyPoll event={descriptor,1,0};if(poll(&event,1,10)<0)return 0;
  if(!event.revents)continue;
  if(read(descriptor,buffer+size,1)!=1)return 0;
  if(buffer[size++]=='\n'){
   const char expected[]="\"status\":\"ready\"";
   for(__SIZE_TYPE__ start=0;start+sizeof(expected)-1<=size;++start){unsigned index=0;while(index<sizeof(expected)-1 && buffer[start+index]==expected[index])++index;if(index==sizeof(expected)-1)return 1;}
   return 0;
  }
 }
 return 0;
}
#endif
