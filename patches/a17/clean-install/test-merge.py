"""Compile the patch's actual clean merge routine against fake boot and storage services."""
from pathlib import Path
import subprocess,tempfile
src=(Path(__file__).parent/'recovery.patch').read_text()
code='\n'.join(l[1:] for l in src.splitlines() if l.startswith('+'))
code=code[code.index('bool NxCompleteClean(Device* device, const std::string& reason) {'):].split('#endif')[0]
pre=r"""
#include <cassert>
#include <chrono>
#include <string>
#include <memory>
#include <unistd.h>
using namespace std::chrono_literals;
bool env=true,mountOK=true,confirm=true,forward=true,mapOK=true,start=true,done=true,unmap=true,bcb=true,format=true;
int wipes=0;
std::string src="_a",slot="_b";
struct Ui { void Print(const char*){} void SetEnableReboot(bool){} };
struct Device { Ui ui; Ui* GetUI(){return &ui;} };
bool NxEnvironment(){return env;}
bool NxConfirm(Device*,bool){return confirm;}
bool clear_bootloader_message(std::string*){return bcb;}
bool WipeData(Device*){++wipes;return format;}
#define access(x,y) (forward?0:-1)
namespace android {
namespace base {
std::string GetProperty(const char*,const char*){return slot;}
bool ReadFileToString(const char*,std::string* s){*s=src;return true;}
}
namespace snapshot {
enum class UpdateState {None, Unverified, Merging, MergeCompleted, MergeFailed};
UpdateState state=UpdateState::Unverified;
struct Mount {bool HasDevice(){return mountOK;}};
struct SnapshotManager {
 static auto New(){return std::make_unique<SnapshotManager>();}
 auto EnsureMetadataMounted(){return std::make_unique<Mount>();}
 UpdateState GetUpdateState(){return state;}
 bool CreateLogicalAndSnapshotPartitions(const char*,std::chrono::milliseconds){return mapOK;}
 bool InitiateMerge(){return start;}
 UpdateState ProcessUpdateState(){return done?UpdateState::MergeCompleted:UpdateState::MergeFailed;}
 bool UnmapAllSnapshots(){return unmap;}
};
}}
"""
post=r"""
int main(){
 using namespace android::snapshot;
 Device d;
 auto run=[&]{return NxCompleteClean(&d,"nx809j_clean_v1"+slot);};
 assert(!NxCompleteClean(&d,"nx809j_clean_v1_a"));
 src="_b";assert(!run());src="_a";
 for(bool* p:{&env,&mountOK,&forward,&confirm,&mapOK,&start,&done,&unmap,&bcb}){
    *p=false;assert(!run());*p=true;
 }
 for(auto s:{UpdateState::None,UpdateState::MergeFailed,UpdateState::MergeCompleted}){
    state=s;assert(!run());
 }
 assert(wipes==0);
 state=UpdateState::Unverified;
 assert(run() && wipes==1);
 src="_b";slot="_a";assert(run() && wipes==2);
 state=UpdateState::Merging;start=false;assert(run() && wipes==3);
 format=false;assert(!run() && wipes==4);
}
"""
with tempfile.TemporaryDirectory() as d:
    exe=Path(d)/'merge'
    subprocess.run(['g++','-std=c++17','-Wall','-Werror','-x','c++','-','-o',exe],input=(pre+code+post).encode(),check=True)
    subprocess.run([exe],check=True)
print('Mocked target recovery tests passed.')
