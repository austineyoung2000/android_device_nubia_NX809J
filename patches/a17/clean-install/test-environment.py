"""Compile the actual recovery gate with simulated properties."""
from pathlib import Path
import subprocess
import tempfile

patch = Path(__file__).with_name("recovery.patch").read_text()
added = "\n".join(line[1:] for line in patch.splitlines() if line.startswith("+"))
start = added.index("static bool NxEnvironment() {")
gate = added[start:added.index("\n}", start)+2]
source = r"""
#include <cassert>
#include <map>
#include <string>
std::map<std::string,std::string> props{
    {"ro.product.device","NX809J"}, {"ro.board.platform","canoe"},
    {"ro.boot.hardware.revision","NX809J_V1AMB"}, {"ro.boot.slot_suffix","_a"},
    {"ro.boot.verifiedbootstate","orange"}, {"ro.virtual_ab.enabled","true"}};
namespace android::base {
std::string GetProperty(const char* k,const char* fallback) {
    return props.count(k) ? props.at(k) : fallback;
}
bool GetBoolProperty(const char* k,bool fallback) {
    return props.count(k) ? props.at(k)=="true" : fallback;
}
}
""" + gate + r"""
int main() {
    for (auto slot : {"_a","_b"}) {
        props["ro.boot.slot_suffix"]=slot;
        props.erase("ro.boot.product.vendor.sku");
        assert(NxEnvironment());
        props["ro.boot.product.vendor.sku"]="canoe";
        assert(NxEnvironment());
        const auto good=props;
        for (const auto& [key,value] : good) {
            props[key]="wrong";
            assert(!NxEnvironment());
            props.erase(key);
            assert(NxEnvironment()==(key=="ro.boot.product.vendor.sku"));
            props=good;
        }
        for (auto rev : {"NX809J_", "XNX809J_V1AMB", "NX809JX_V1AMB"}) {
            props["ro.boot.hardware.revision"]=rev;
            assert(!NxEnvironment());
        }
        props=good;
        props["ro.boot.verifiedbootstate"]="green";
        assert(!NxEnvironment());
        props=good;
    }
}
"""
with tempfile.TemporaryDirectory() as temp:
    exe = Path(temp)/"gate"
    subprocess.run(["g++","-std=c++17","-Wall","-Werror","-x","c++","-","-o",exe],
                   input=source, text=True, check=True)
    subprocess.run([exe],check=True)
print("NX809J simulated recovery property checks passed on both slots.")
