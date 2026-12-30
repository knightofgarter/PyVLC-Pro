#import <Foundation/Foundation.h>
#import <MediaPlayer/MediaPlayer.h>
#ifndef REMOTE_ONLY
#include <Python.h>
#include "launch.h"
#endif

typedef void (*Command)(int, double);
static NSMutableArray *handlers;

void remoteStop(void) {
    for (NSArray *pair in handlers) {
        MPRemoteCommand *command = pair[0];
        [command removeTarget:pair[1]];
    }
    handlers = nil;
    MPNowPlayingInfoCenter *info = MPNowPlayingInfoCenter.defaultCenter;
    info.playbackState = MPNowPlayingPlaybackStateStopped;
    info.nowPlayingInfo = nil;
}

void remoteStart(Command send) {
    MPRemoteCommandCenter *center = MPRemoteCommandCenter.sharedCommandCenter;
    handlers = [NSMutableArray array];
    NSArray *commands = @[center.playCommand,center.pauseCommand,center.togglePlayPauseCommand,
                          center.nextTrackCommand,center.previousTrackCommand,
                          center.changePlaybackPositionCommand,center.stopCommand];
    for (int i=0; i<commands.count; ++i) {
        MPRemoteCommand *command = commands[i];
        id token = [command addTargetWithHandler:^MPRemoteCommandHandlerStatus(MPRemoteCommandEvent *event) {
            double position = 0;
            if (i == 5) position = ((MPChangePlaybackPositionCommandEvent *)event).positionTime;
            send(i,position);
            return MPRemoteCommandHandlerStatusSuccess;
        }];
        [handlers addObject:@[command,token]];
        command.enabled = YES;
    }
}

void remoteInfo(const char *title,double elapsed,double duration,double rate,int seekable,int multiple) {
    MPRemoteCommandCenter *center = MPRemoteCommandCenter.sharedCommandCenter;
    center.nextTrackCommand.enabled = center.previousTrackCommand.enabled = multiple;
    center.changePlaybackPositionCommand.enabled = seekable;
    MPNowPlayingInfoCenter *info = MPNowPlayingInfoCenter.defaultCenter;
    NSMutableDictionary *data = [@{MPMediaItemPropertyTitle:@(title),
        MPNowPlayingInfoPropertyElapsedPlaybackTime:@(elapsed),
        MPNowPlayingInfoPropertyPlaybackRate:@(rate)} mutableCopy];
    if (duration>0) data[MPMediaItemPropertyPlaybackDuration] = @(duration);
    info.nowPlayingInfo = data;
    info.playbackState = rate>0 ? MPNowPlayingPlaybackStatePlaying : MPNowPlayingPlaybackStatePaused;
}

#ifndef REMOTE_ONLY
int main(int argc, char **argv) {
    @autoreleasepool {
        char *args[argc+5];
        args[0]=PYTHON_BIN;
        args[1]="-I";
        args[2]="-c";
        args[3]=PLAYER_SCRIPT;
        for (int i=1;i<argc;i++) args[i+3]=argv[i];
        args[argc+3]=NULL;
        return Py_BytesMain(argc+3,args);
    }
}
#endif
