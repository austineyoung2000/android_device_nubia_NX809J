#!/usr/bin/env python3
"""Host compile/test of actual profile and palette code with deterministic Android-service stubs.
Not an Android framework compile, nor proof of actual hardware behavior.
"""
from pathlib import Path
import subprocess
import tempfile
import shutil

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "RedMagicControl/src/com/nubia/rmcontrol"
STUBS = {
    "android/os/Build.java": 'package android.os; public class Build { public static String DEVICE="NX809J"; }',
    "android/os/Bundle.java": '''package android.os; public class Bundle {
        public void putString(String k,String v){} public void putInt(String k,int v){}
        public void putStringArray(String k,String[] v){} public void putIntArray(String k,int[] v){}
    }''',
    "android/os/Looper.java": 'package android.os; public class Looper { public static Looper getMainLooper(){return new Looper();} }',
    "android/os/Handler.java": '''package android.os; public class Handler {
        public Handler(Looper l){} public void removeCallbacks(Runnable r){}
        public boolean post(Runnable r){r.run();return true;} public boolean postDelayed(Runnable r,long n){return true;}
    }''',
    "android/os/PowerManager.java": 'package android.os; public class PowerManager { public boolean on=true; public boolean isInteractive(){return on;} }',
    "android/app/KeyguardManager.java": 'package android.app; public class KeyguardManager { public boolean locked=false; public boolean isKeyguardLocked(){return locked;} }',
    "android/content/ComponentName.java": 'package android.content; public class ComponentName { String p; public ComponentName(String p){this.p=p;} public String getPackageName(){return p;} }',
    "android/app/ActivityTaskManager.java": '''package android.app; import android.content.ComponentName; public class ActivityTaskManager {
        public static String focused=""; public static ActivityTaskManager getService(){return new ActivityTaskManager();}
        public static class RootTaskInfo { public int displayId=0; public ComponentName topActivity=new ComponentName(focused); }
        public RootTaskInfo getFocusedRootTaskInfo(){return new RootTaskInfo();}
    }''',
    "android/content/Intent.java": '''package android.content; public class Intent {
        public static final String ACTION_SCREEN_OFF="off", ACTION_SCREEN_ON="on", ACTION_USER_PRESENT="unlock";
        String action; public Intent(String s){action=s;} public String getAction(){return action;}
    }''',
    "android/content/IntentFilter.java": 'package android.content; public class IntentFilter { public void addAction(String s){} }',
    "android/content/BroadcastReceiver.java": 'package android.content; public abstract class BroadcastReceiver { public abstract void onReceive(Context c,Intent i); }',
    "android/content/pm/PackageManager.java": '''package android.content.pm; public class PackageManager {
        public boolean toolbox=false; public static class NameNotFoundException extends Exception{}
        public Object getApplicationInfo(String p,int flags) throws NameNotFoundException {
            if(!toolbox)throw new NameNotFoundException(); return new Object();
        }
    }''',
    "android/content/SharedPreferences.java": '''package android.content; import java.util.*;
        public class SharedPreferences {
        Map<String,String> map=new HashMap<>();
        public String getString(String k,String d){return map.getOrDefault(k,d);}
        public boolean contains(String k){return map.containsKey(k);}
        public Editor edit(){return new Editor();}
        public class Editor { Map<String,String> edits=new HashMap<>();
            public Editor putString(String k,String v){edits.put(k,v);return this;}
            public Editor remove(String k){edits.put(k,null);return this;}
            public boolean commit(){edits.forEach((k,v)->{if(v==null)map.remove(k);else map.put(k,v);});return true;}
        }
    }''',
    "android/content/Context.java": '''package android.content; import android.os.PowerManager; import android.app.KeyguardManager;
        import android.content.pm.PackageManager; import java.util.*;
        public class Context {
        public static final int MODE_PRIVATE=0, RECEIVER_NOT_EXPORTED=4;
        public final PowerManager power=new PowerManager(); public final KeyguardManager lock=new KeyguardManager();
        public final PackageManager pm=new PackageManager(); BroadcastReceiver receiver;
        final Map<String,SharedPreferences> prefs=new HashMap<>();
        public Context getApplicationContext(){return this;}
        public <T> T getSystemService(Class<T> type){return type.cast(type==PowerManager.class?power:lock);}
        public PackageManager getPackageManager(){return pm;}
        public SharedPreferences getSharedPreferences(String n,int flags){return prefs.computeIfAbsent(n,k->new SharedPreferences());}
        public Intent registerReceiver(BroadcastReceiver r,IntentFilter f,int flags){receiver=r;return null;}
        public void send(String s){receiver.onReceive(this,new Intent(s));}
    }''',
    "android/view/Display.java": 'package android.view; public class Display { public static final int DEFAULT_DISPLAY=0; }',
    "android/view/InputDevice.java": '''package android.view; public class InputDevice {
        public static boolean bridge=false; public static int[] getDeviceIds(){return bridge?new int[]{1}:new int[0];}
        public static InputDevice getDevice(int id){return new InputDevice();} public String getName(){return "redmagic_trigger_bridge";}
    }''',
    "android/util/Log.java": 'package android.util; public class Log { public static int i(String t,String m){return 0;} public static int w(String t,String m){return 0;} }',
    "com/nubia/rmcontrol/Prop.java": '''package com.nubia.rmcontrol; import java.util.*; final class Prop {
        static Map<String,String> values=new HashMap<>(); static String denied="";
        static String get(String k,String d){return values.getOrDefault(k,d);}
        static boolean getBool(String k,boolean d){String s=get(k,d?"1":"0");return s.equals("1")||s.equals("true");}
        static void set(String k,String v){if(!k.equals(denied))values.put(k,v);}
    }''',
    "com/nubia/rmcontrol/ChargeSeparation.java": 'package com.nubia.rmcontrol; final class ChargeSeparation { static final String PROP_GAME="persist.sys.rm.chargesep.game"; static void reevaluate(){} }',
    "com/nubia/rmcontrol/TriggerProfiles.java": 'package com.nubia.rmcontrol; import android.content.Context; import java.util.*; final class TriggerProfiles { static List<String> games(Context c){return Arrays.asList("game.a","game.b");} }',
    "com/nubia/rmcontrol/NativeProfilesTest.java": '''package com.nubia.rmcontrol;
        import android.content.*; import android.app.ActivityTaskManager; import android.view.InputDevice;
        public class NativeProfilesTest {
            static int idx(String id){for(int i=0;i<NativeGameOptions.OPTIONS.length;i++)
                if(NativeGameOptions.OPTIONS[i].id.equals(id))return i; throw new AssertionError(id);}
            static void eq(Object a,Object b){if(!a.equals(b))throw new AssertionError(a+" != "+b);}
            static void yes(boolean v){if(!v)throw new AssertionError("false");}
            static void focus(Context c,String p){ActivityTaskManager.focused=p;NativeGameProfiles.onForeground(c,p);}
            public static void main(String[] args){
                for(int z=1;z<=3;z++)for(int v=0;v<4*NativeLedPalette.count(z);v++){
                    String raw=NativeLedPalette.encode(z,v);eq(NativeLedPalette.decode(z,raw),v);
                    if(z!=3)yes(!raw.endsWith("101"));
                }
                yes(!NativeLedPalette.valid(1,32));
                eq(NativeLedPalette.encode(2,8+5),"0x2002007");
                Context c=new Context(); NativeGameProfiles.start(c);
                String fan="persist.sys.rm.gamecool.fan", pump="persist.sys.cooling.level", map="persist.sys.rm.trig_map";
                Prop.set(fan,"auto");Prop.set(pump,"0");Prop.set(map,"0");Prop.set("sys.rm.game_front","1");
                int[] a=NativeGameOptions.inherited();a[idx("fan")]=4;a[idx("pump")]=1;a[idx("map")]=1;
                int[] b=NativeGameOptions.inherited();b[idx("fan")]=6;
                yes(NativeGameProfiles.save(c,"game.a",a));yes(NativeGameProfiles.save(c,"game.b",b));
                focus(c,"game.a");eq(Prop.get(fan,""),"3");eq(Prop.get(pump,""),"1");eq(Prop.get(map,""),"1");
                eq(NativeGameProfiles.defaults(c)[idx("fan")],1);
                focus(c,"game.b");eq(Prop.get(fan,""),"5");eq(Prop.get(pump,""),"0");eq(Prop.get(map,""),"0");
                Prop.set(fan,"2");focus(c,"launcher");eq(Prop.get(fan,""),"2");
                focus(c,"game.a");eq(Prop.get(fan,""),"3");
                c.power.on=false;c.send(Intent.ACTION_SCREEN_OFF);eq(Prop.get(fan,""),"2");eq(Prop.get(pump,""),"0");
                c.power.on=true;c.send(Intent.ACTION_USER_PRESENT);eq(Prop.get(fan,""),"3");
                NativeGameProfiles.start(c);eq(Prop.get(fan,""),"2");eq(Prop.get(map,""),"0");
                focus(c,"game.a");eq(Prop.get(fan,""),"3");
                c.pm.toolbox=true;focus(c,"game.a");eq(Prop.get(fan,""),"2");
                c.pm.toolbox=false;InputDevice.bridge=true;focus(c,"game.a");eq(Prop.get(fan,""),"2");
                InputDevice.bridge=false;focus(c,"game.a");eq(Prop.get(fan,""),"3");
                focus(c,"launcher");Prop.denied=pump;focus(c,"game.a");eq(Prop.get(fan,""),"2");eq(Prop.get(map,""),"0");
                Prop.denied="";focus(c,"launcher");focus(c,"game.a");eq(Prop.get(fan,""),"3");
                yes(NativeGameProfiles.save(c,"game.a",NativeGameOptions.inherited()));eq(Prop.get(fan,""),"2");
                int[] invalid=NativeGameOptions.inherited();invalid[idx("gpu")]=9999;yes(!NativeGameProfiles.save(c,"game.a",invalid));
                yes(!NativeGameProfiles.save(c,"launcher",b));
                android.os.Build.DEVICE="husky";yes(!NativeGameProfiles.save(c,"game.a",a));
                System.out.println("PASS native palette, profile apply/switch/restore, screen lock, restart, external changes, ownership gates, denied write, reset, invalid values and device gating");
            }
        }
    ''',
}
with tempfile.TemporaryDirectory() as tmp:
    temp=Path(tmp); sources=[]
    for name, content in STUBS.items():
        p=temp/name; p.parent.mkdir(parents=True,exist_ok=True);p.write_text(content);sources.append(str(p))
    sources += [str(SRC / name) for name in ("NativeGameOptions.java","NativeGameProfiles.java","NativeLedPalette.java")]
    java=shutil.which("java")
    compiler=[shutil.which("javac")] if shutil.which("javac") else [java,"-m","jdk.compiler/com.sun.tools.javac.Main"]
    subprocess.run(compiler+["-d",str(temp/"out")]+sources,check=True)
    subprocess.run([java,"-cp",str(temp/"out"),"com.nubia.rmcontrol.NativeProfilesTest"],check=True)
