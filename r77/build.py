"""Build the R77 variant of the pinned DumberOS 20261215 Dialer."""
from pathlib import Path
import re
root=Path('decoded')
old='com.android.dialer'
new='com.r77cell.dialer'
suffixes=['.files','.androidx-startup','.blocking.filterednumberprovider','.annotatedcalllog','.lookup','.phonelookuphistory','.preferredsimfallback','.permission.DIALER_ORIGIN','.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION']
p=root/'AndroidManifest.xml'
data=p.read_bytes()
for suffix in suffixes+['']:
    a=(old+suffix).encode('utf-16-le')+b'\0\0'
    b=(new+suffix).encode('utf-16-le')+b'\0\0'
    assert len(a)==len(b) and a in data,suffix
    data=data.replace(a,b)
# Append one package query without deleting the existing DAV contact providers.
import struct
def word(b,off): return struct.unpack_from('<I',b,off)[0]
def put(b,off,v): struct.pack_into('<I',b,off,v)
def add_visibility(b,target):
    b=bytearray(b)
    pool=8
    assert word(b,pool)==0x001c0001
    count=word(b,pool+8)
    assert word(b,pool+12)==0 and not (word(b,pool+16)&256)
    start=word(b,pool+20)
    size=word(b,pool+4)
    assert start==28+4*count
    pos=pool+size
    raw='com.dumbermini.davx'.encode('utf-16-le')
    ix=next(i for i in range(count) if b[pool+start+word(b,pool+28+i*4)+2:][:len(raw)]==raw)
    while pos<len(b):
        length=word(b,pos+4)
        assert length>0
        if b[pos:pos+2]==b'\x02\x01' and length==56 and word(b,pos+52)==ix:
            assert b[pos+56:pos+58]==b'\x03\x01'
            copy=b[pos:pos+56+word(b,pos+60)]
            put(copy,52,count)
            if word(copy,44)==ix:put(copy,44,count)
            b[pos:pos]=copy
            break
        pos+=length
    else: raise ValueError('missing package query')
    entry=struct.pack('<H',len(target))+target.encode('utf-16-le')+bytes(2)
    entry+=bytes(-len(entry)%4)
    b[pool+size:pool+size]=entry
    b[pool+start:pool+start]=struct.pack('<I',size-start)
    put(b,pool+8,count+1)
    put(b,pool+20,start+4)
    put(b,pool+4,size+4+len(entry))
    put(b,pool+16,0)
    put(b,4,len(b))
    return b
data=add_visibility(data,'il.r77.record')
p.write_bytes(data)
smali=root/'smali'
for p in smali.rglob('*.smali'):
    s=p.read_text()
    if old not in s: continue
    t=s.replace('"'+old+'"','"'+new+'"')
    for suffix in suffixes:
        t=t.replace(old+suffix,new+suffix)
    if s!=t:p.write_text(t)

def method(cls,name,edit):
    p=smali/('com/android/'+cls+'.smali')
    src=p.read_text()
    pattern=r'(?ms)^\.method [^\n]* '+re.escape(name)+r'\(.*?^\.end method'
    hits=list(re.finditer(pattern,src))
    assert len(hits)==1,(name,len(hits))
    h=hits[0]
    t=edit(h.group())
    assert t!=h.group(),name
    p.write_text(src[:h.start()]+t+src[h.end():])

def insert(s,code):
    return re.sub(r'(?m)^    \.locals \d+',lambda m:m.group()+'\n'+code,s,count=1)

# Keep the normal Android Telecom path, including its SIM and permission checks.
method('dialer/dumber/CallRouteActivity','intercept',lambda s:s.splitlines()[0]+'''
    .locals 1
    const/4 v0, 0x0
    return v0
.end method''')
method('contacts/common/widget/SelectPhoneAccountDialogFragment','onStart',
       lambda s:s[:s.index('->onStart()V')]+'''->onStart()V
    return-void
.end method''')
# Restore the always-present slot as Add Call for the nonprivileged APK.
# Use the existing localized label and vector. Check Telecom before muting.
button='incallui/incall/impl/ButtonController$MinimizeButtonController'
def relabel(s):
    for src,dst in [('0x7f110205','0x7f110215'),('0x7f11021b','0x7f110215'),('0x7f08009e','0x7f08010c')]:
        assert src in s,src
        s=s.replace(src,dst)
    return s
method(button,'<init>',relabel)
adapter=smali/'com/android/incallui/call/TelecomAdapter.smali'
with adapter.open('a') as f:
    f.write('''
.method public static r77CanAddCall()Z
    .locals 1
    invoke-static {}, Lcom/android/incallui/call/TelecomAdapter;->getInstance()Lcom/android/incallui/call/TelecomAdapter;
    move-result-object v0
    iget-object v0, v0, Lcom/android/incallui/call/TelecomAdapter;->inCallService:Landroid/telecom/InCallService;
    if-eqz v0, :none
    invoke-virtual {v0}, Landroid/telecom/InCallService;->canAddCall()Z
    move-result v0
    return v0
    :none
    const/4 v0, 0x0
    return v0
.end method
''')
method(button,'onClick',lambda s:s.splitlines()[0]+'''
    .locals 3
    invoke-static {}, Lcom/android/incallui/call/TelecomAdapter;->r77CanAddCall()Z
    move-result v0
    if-eqz v0, :blocked
    invoke-static {}, Lcom/android/incallui/InCallPresenter;->getInstance()Lcom/android/incallui/InCallPresenter;
    move-result-object v0
    invoke-virtual {v0}, Lcom/android/incallui/InCallPresenter;->addCallClicked()V
    return-void
    :blocked
    invoke-virtual {p1}, Landroid/view/View;->getContext()Landroid/content/Context;
    move-result-object v0
    const-string v1, "Can't add another call right now"
    const/4 v2, 0x0
    invoke-static {v0,v1,v2}, Landroid/widget/Toast;->makeText(Landroid/content/Context;Ljava/lang/CharSequence;I)Landroid/widget/Toast;
    move-result-object v0
    invoke-virtual {v0}, Landroid/widget/Toast;->show()V
    return-void
.end method''')
nav='dialer/main/impl/bottomnav/BottomNavBar'
method(nav,'selectTab',lambda s:insert(s,'''    if-nez p1, :r77_tab
    const/4 p1, 0x1
    :r77_tab'''))
def hide(s):
    assert '->speedDial:' in s
    item=re.search(r'->speedDial:(L[^;]+;)',s)[1]
    return s.replace('    return-void','''    iget-object v0, p0, Lcom/android/dialer/main/impl/bottomnav/BottomNavBar;->speedDial:'''+item+'''
    const/16 v1, 0x8
    invoke-virtual {v0, v1}, Landroid/view/View;->setVisibility(I)V
    return-void''')
method(nav,'onFinishInflate',hide)
main='dialer/main/impl/MainActivity'
call='    invoke-direct {p0}, Lcom/android/dialer/main/impl/MainActivity;->r77Return()V'
marker='->setIntent(Landroid/content/Intent;)V'
method(main,'onNewIntent',lambda s:s.replace(marker,marker+'\n'+call))
method(main,'onCreate',lambda s:s.replace('    return-void','    invoke-static {p0}, Lcom/android/incallui/R77Keys;->verifyLink(Landroid/app/Activity;)V\n    return-void'))
for event in ['onCreate']:
    method(main,event,lambda s:s.replace('    return-void',call+'\n    return-void'))
with (smali/('com/android/'+main+'.smali')).open('a') as f:
    f.write('''
.method private r77Return()V
    .locals 3
    invoke-virtual {p0}, Landroid/app/Activity;->getIntent()Landroid/content/Intent;
    move-result-object v0
    if-eqz v0, :done
    invoke-virtual {v0}, Landroid/content/Intent;->getAction()Ljava/lang/String;
    move-result-object v0
    const-string v1, "android.intent.action.MAIN"
    invoke-virtual {v1, v0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v2
    if-nez v2, :show
    const-string v1, "android.intent.action.CALL_BUTTON"
    invoke-virtual {v1, v0}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v2
    if-eqz v2, :done
    :show
    invoke-direct {p0}, Lcom/android/dialer/main/impl/MainActivity;->r77Show()Z
    :done
    return-void
.end method

.method private r77Show()Z
    .locals 2
    invoke-static {p0}, Lcom/android/dialer/telecom/TelecomUtil;->isDefaultDialer(Landroid/content/Context;)Z
    move-result v0
    if-eqz v0, :done
    const-string v0, "telecom"
    invoke-virtual {p0, v0}, Landroid/content/Context;->getSystemService(Ljava/lang/String;)Ljava/lang/Object;
    move-result-object v0
    check-cast v0, Landroid/telecom/TelecomManager;
    invoke-virtual {v0}, Landroid/telecom/TelecomManager;->isInCall()Z
    move-result v1
    if-nez v1, :active
    const/4 v0, 0x0
    return v0
    :active
    const/4 v1, 0x0
    invoke-virtual {v0, v1}, Landroid/telecom/TelecomManager;->showInCallScreen(Z)V
    const/4 v0, 0x1
    :done
    return v0
.end method

.method public dispatchKeyEvent(Landroid/view/KeyEvent;)Z
    .locals 2
    invoke-static {p0, p1}, Lcom/android/incallui/R77Keys;->dialKeys(Landroid/app/Activity;Landroid/view/KeyEvent;)Z
    move-result v0
    if-eqz v0, :r77_original
    return v0
    :r77_original
    invoke-virtual {p1}, Landroid/view/KeyEvent;->getKeyCode()I
    move-result v0
    const/4 v1, 0x5
    if-ne v0, v1, :normal
    invoke-virtual {p1}, Landroid/view/KeyEvent;->getAction()I
    move-result v0
    if-nez v0, :normal
    invoke-direct {p0}, Lcom/android/dialer/main/impl/MainActivity;->r77Show()Z
    move-result v0
    if-eqz v0, :normal
    return v0
    :normal
    invoke-super {p0, p1}, Lcom/android/dialer/util/TransactionSafeActivity;->dispatchKeyEvent(Landroid/view/KeyEvent;)Z
    move-result v0
    return v0
.end method
''')

# Android consumes D-pad volume globally unless key_dpad_call_active_action=0.
# Handle only the in-call window. Other activities retain ordinary key dispatch.
activity=smali/'com/android/incallui/InCallActivity.smali'
assert ' dispatchKeyEvent(' not in activity.read_text()
with activity.open('a') as f:
    f.write('''
.method public dispatchKeyEvent(Landroid/view/KeyEvent;)Z
    .locals 1
    invoke-static {p0, p1}, Lcom/android/incallui/R77Keys;->handle(Landroid/app/Activity;Landroid/view/KeyEvent;)Z
    move-result v0
    if-nez v0, :handled
    invoke-super {p0, p1}, Lcom/android/incallui/TransactionSafeFragmentActivity;->dispatchKeyEvent(Landroid/view/KeyEvent;)Z
    move-result v0
    :handled
    return v0
.end method

.method public onWindowFocusChanged(Z)V
    .locals 0
    if-nez p1, :base
    invoke-static {p0}, Lcom/android/incallui/R77Keys;->cancel(Landroid/app/Activity;)V
    :base
    invoke-super {p0, p1}, Lcom/android/incallui/TransactionSafeFragmentActivity;->onWindowFocusChanged(Z)V
    return-void
.end method
''')
Path('R77Keys.java').write_text('''
package com.android.incallui;

import android.app.Activity;
import android.media.AudioManager;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewConfiguration;

public final class R77Keys implements Runnable {
    public static void attach(View root) { R77History.attach(root); }
    public static void verifyLink(Activity a) {
        android.content.pm.PackageManager pm=a.getPackageManager();
        android.content.Intent i=new android.content.Intent().setClassName("il.r77.record","il.r77.record.Bridge");
        boolean ok=pm.resolveService(i,0)!=null && pm.checkSignatures(a.getPackageName(),"il.r77.record")==0;
        android.util.Log.i("R77Record","Signed recorder link visible: "+ok);
    }
    public static boolean requestSoundAccess(Activity a, String fragment) {
        return R77History.requestSoundAccess(a, fragment);
    }
    private static final Handler queue = new Handler(Looper.getMainLooper());
    private static final java.util.WeakHashMap<Activity,String> waiting = new java.util.WeakHashMap<>();
    private static final java.util.WeakHashMap<Activity,Integer> consumed = new java.util.WeakHashMap<>();
    private static android.widget.EditText field(Activity a) {
        View v = a.findViewById(0x7f090143);
        return v instanceof android.widget.EditText && v.isShown() ? (android.widget.EditText)v : null;
    }
    private static void flush(Activity a,int tries) {
        if (!waiting.containsKey(a)) return;
        if (a.isDestroyed() || a.isFinishing() || tries == 0) {waiting.remove(a); return;}
        android.widget.EditText input = field(a);
        if (input == null) {queue.postDelayed(() -> flush(a,tries-1),25); return;}
        String pending = waiting.remove(a);
        input.requestFocus();
        input.setText(pending);
        input.setSelection(input.length());
    }
    public static boolean dialKeys(Activity a,KeyEvent e) {
        int k=e.getKeyCode();
        if (e.getAction()==KeyEvent.ACTION_UP && Integer.valueOf(k).equals(consumed.get(a))) {
            consumed.remove(a);return true;
        }
        if(e.getAction()!=KeyEvent.ACTION_DOWN || e.isCtrlPressed() || e.isAltPressed())return false;
        android.widget.EditText input=field(a);
        boolean back=k==KeyEvent.KEYCODE_BACK || k==KeyEvent.KEYCODE_DEL;
        char ch=k>=7 && k<=16 ? (char)('0'+k-7) : k==17 ? '*' : k==18 ? '#' :
                k>=144 && k<=153 ? (char)('0'+k-144) : 0;
        if (!back && ch==0)return false;
        if (waiting.containsKey(a)) {
            String s=waiting.get(a);
            if (back) waiting.put(a,s.isEmpty() ? s : s.substring(0,s.length()-1));
            else if(e.getRepeatCount()==0)waiting.put(a,s+ch);
        } else if (input!=null) {
            String s=android.telephony.PhoneNumberUtils.stripSeparators(input.getText().toString());
            if (back) {
                if(s.isEmpty())return false;
                input.requestFocus();
                if(s.length()==1)input.getText().clear();
                else input.setText(s.substring(0,s.length()-1));
                input.setSelection(input.length());
            } else if ("*#06".equals(s) && ch=='#') {
                input.getText().clear();
                deviceInfo(a);
            } else {
                if (!input.hasFocus())input.requestFocus();
                return false;
            }
        } else {
            if(back || a.getCurrentFocus() instanceof android.widget.EditText)return false;
            View fab = a.findViewById(0x7f09017e);
            if(fab==null || !fab.isEnabled() || !fab.performClick())return false;
            waiting.put(a,Character.toString(ch));
            queue.post(() -> flush(a,32));
        }
        consumed.put(a,k);
        return true;
    }
    public static void deviceInfo(android.content.Context a) {
        try {
            a.startActivity(new android.content.Intent(android.provider.Settings.ACTION_DEVICE_INFO_SETTINGS)
                .putExtra(":settings:fragment_args_key", "imei_info"));
        } catch (android.content.ActivityNotFoundException | SecurityException ex) {
            android.widget.Toast.makeText(a,"Open Settings > About phone for IMEI",1).show();
        }
    }
    private static final java.util.Set<android.telecom.Call> liveCalls = new java.util.HashSet<>();
    private static R77Record current;
    private static java.lang.ref.WeakReference<View> recordView=new java.lang.ref.WeakReference<>(null);
    public static void onAdded(android.telecom.Call call){ liveCalls.add(call); }
    public static void onRemoved(android.telecom.Call call){
        liveCalls.remove(call);
        if(current!=null && current.call==call) current.close(null);
    }
    public static void onDisconnected(){
        liveCalls.clear();
        if(current!=null)current.close(null);
    }
    public static void bindRecord(View v){
        if(v==null)return;
        recordView=new java.lang.ref.WeakReference<>(v);
        v.post(R77Keys::label);
    }
    private static void label(){
        View v=recordView.get();
        if(v==null)return;
        int id=current!=null && current.confirmed?0x7f1102e3:0x7f1102e1;
        CharSequence previous=v.getContentDescription();
        if(!v.getContext().getText(0x7f1102e1).equals(previous)
          && !v.getContext().getText(0x7f1102e3).equals(previous))return;
        v.setContentDescription(v.getContext().getText(id));
        try {v.getClass().getMethod("setLabelText",int.class).invoke(v,id);}
        catch(Exception e){android.util.Log.w("R77Record","Label refresh failed");}
    }
    public static void toggleRecord(View v){
        bindRecord(v);
        if(current!=null){current.close("Recording stopped");return;}
        for(android.telecom.Call c:liveCalls){
            if(c.getState()!=android.telecom.Call.STATE_ACTIVE)continue;
            current=new R77Record(v.getContext().getApplicationContext(),c);
            current.begin();return;
        }
        android.widget.Toast.makeText(v.getContext(),"Wait for the call to connect",0).show();
    }
    private static final class R77Record extends android.os.Binder implements android.content.ServiceConnection {
        final android.content.Context ctx;
        final android.telecom.Call call;
        android.os.IBinder bridge;
        boolean bound,confirmed;
        R77Record(android.content.Context a,android.telecom.Call c){ctx=a;call=c;}
        final android.telecom.Call.Callback state=new android.telecom.Call.Callback(){
            @Override public void onStateChanged(android.telecom.Call c,int s){
                if(s!=android.telecom.Call.STATE_ACTIVE)close(null);
            }
        };
        void begin(){
            try{
                call.registerCallback(state,queue);
                android.content.Intent i=new android.content.Intent().setClassName("il.r77.record","il.r77.record.Bridge");
                bound=ctx.bindService(i,this,android.content.Context.BIND_AUTO_CREATE);
                if(!bound){close("MediaTek recorder unavailable");return;}
                queue.postDelayed(()->{if(current==this&&!confirmed)close("Recorder did not confirm start");},6500);
            }catch(RuntimeException e){close("Recorder access unavailable");}
        }
        void command(int code)throws android.os.RemoteException{
            android.os.Parcel p=android.os.Parcel.obtain();
            try{
                p.writeInterfaceToken("il.r77.record.Bridge");
                p.writeStrongBinder(this);
                if(!bridge.transact(code,p,null,android.os.IBinder.FLAG_ONEWAY))throw new android.os.RemoteException();
            }finally{p.recycle();}
        }
        public void onServiceConnected(android.content.ComponentName n, android.os.IBinder b){
            if(current!=this || call.getState()!=android.telecom.Call.STATE_ACTIVE){close(null);return;}
            if(ctx.getPackageManager().checkSignatures(ctx.getPackageName(),n.getPackageName())!=0){
                close("Recorder signature mismatch");return;
            }
            bridge=b;
            try{command(1);}catch(Exception e){close("Recorder unavailable");}
        }
        public void onServiceDisconnected(android.content.ComponentName n){close("Recorder disconnected");}
        @Override protected boolean onTransact(int op,android.os.Parcel data,android.os.Parcel reply,int flags)throws android.os.RemoteException{
            if(op!=1&&op!=2)return super.onTransact(op,data,reply,flags);
            data.enforceInterface("com.mediatek.internal.telecom.ICallRecorderCallback");
            int value=data.readInt();
            if(op==1)queue.post(()->{
                if(current!=this)return;
                if(value==1){confirmed=true;label();android.widget.Toast.makeText(ctx,"Recording started",0).show();}
                else if(value<0 || confirmed)close(value<0?"Recorder unavailable":"Recording stopped");
            });
            if(reply!=null)reply.writeNoException();
            return true;
        }
        void close(String status){
            if(current!=this)return;
            current=null;
            call.unregisterCallback(state);
            if(bridge!=null)try{command(2);}catch(Exception ignored){}
            if(bound)try{ctx.unbindService(this);}catch(Exception ignored){}
            label();
            if(status!=null)android.widget.Toast.makeText(ctx,status,0).show();
        }
    }
    private static R77Keys pending;
    private final Activity owner;
    private final int code;
    private final long start;
    private boolean adjusted;
    private long lastStep;

    private R77Keys(Activity a, KeyEvent e) {
        owner = a;
        code = e.getKeyCode();
        start = e.getDownTime();
    }
    public static void cancel(Activity a) {
        if (pending != null && pending.owner == a) {
            queue.removeCallbacks(pending);
            pending = null;
        }
    }
    public static boolean handle(Activity a, KeyEvent e) {
        int k = e.getKeyCode();
        if (k != KeyEvent.KEYCODE_DPAD_UP && k != KeyEvent.KEYCODE_DPAD_DOWN) return false;
        if (!e.hasNoModifiers()) return false;
        if (e.getAction() == KeyEvent.ACTION_DOWN) {
            if (e.getRepeatCount() == 0) {
                if (pending != null) cancel(pending.owner);
                pending = new R77Keys(a, e);
                // A queued timer can fire after a dropped key-up or delayed UI dispatch.
                // Only an actual repeat or a matching release can prove a hold.
            } else if (pending != null && pending.owner == a && pending.code == k
                    && e.getDownTime() == pending.start && !e.isCanceled()
                    && e.getEventTime() - pending.start >= Math.max(600,ViewConfiguration.getLongPressTimeout())
                    && e.getEventTime() - pending.lastStep >= 250) {
                pending.run();
            }
            return true;
        }
        if (e.getAction() != KeyEvent.ACTION_UP) return false;
        R77Keys p = pending;
        if (p == null || p.owner != a || p.code != k) return true;
        if (p.start == e.getDownTime() && !e.isCanceled() && a.hasWindowFocus() && !p.adjusted) {
            if (e.getEventTime() - p.start >= Math.max(600,ViewConfiguration.getLongPressTimeout())) p.run();
            else {
                int dir = k == KeyEvent.KEYCODE_DPAD_UP ? View.FOCUS_UP : View.FOCUS_DOWN;
                View here = a.getCurrentFocus();
                View root = a.getWindow().getDecorView();
                View next = here == null ? null : here.focusSearch(dir);
                if (next != null) next.requestFocus(dir);
                else if (here == null) root.requestFocus(View.FOCUS_FORWARD);
            }
        }
        cancel(a);
        return true;
    }
    public void run() {
        if (pending != this || !owner.hasWindowFocus() || owner.isFinishing() || owner.isDestroyed()) return;
        adjusted = true;
        lastStep = SystemClock.uptimeMillis();
        AudioManager audio = owner.getSystemService(AudioManager.class);
        if (audio == null) return;
        int mode = audio.getMode();
        if (mode != AudioManager.MODE_IN_CALL && mode != AudioManager.MODE_IN_COMMUNICATION) return;
        try {
            audio.adjustStreamVolume(AudioManager.STREAM_VOICE_CALL,
                code == KeyEvent.KEYCODE_DPAD_UP ? AudioManager.ADJUST_RAISE : AudioManager.ADJUST_LOWER,
                AudioManager.FLAG_SHOW_UI);
        } catch (SecurityException denied) {
            android.util.Log.w("R77Keys", "Voice volume denied");
        }
    }
}
''')

# Intercept the actual preference fragment transition, before the transaction.
method('dialer/app/settings/DialerSettingsActivity','onPreferenceStartFragment',
       lambda s:insert(s,'''    invoke-virtual {p2}, Landroidx/preference/Preference;->getFragment()Ljava/lang/String;
    move-result-object v0
    invoke-static {p0, v0}, Lcom/android/incallui/R77Keys;->requestSoundAccess(Landroid/app/Activity;Ljava/lang/String;)Z
    move-result v0
    if-eqz v0, :r77_granted
    return v0
    :r77_granted'''))
method('dialer/app/settings/SoundSettingsFragment','onResume',
       lambda s:s.replace('Landroidx/activity/ComponentActivity;->onBackPressed()V',
                          'Landroid/app/Activity;->finish()V'))
def wire(s):
    return re.sub(r'(?m)^    return-object ([vp]\d+)$',
        r'    invoke-static {\1}, Lcom/android/incallui/R77Keys;->attach(Landroid/view/View;)V\n    return-object \1',s)
method('dialer/dialpadview/DialpadFragment','onCreateView',wire)
with Path('R77Keys.java').open('a') as out:
    out.write('''
final class R77History implements android.text.TextWatcher {
    private final java.util.HashMap<String,String> names = new java.util.HashMap<>();
    private final android.widget.EditText digits;
    private final android.widget.LinearLayout rows;
    private final java.util.LinkedHashMap<String,String> numbers = new java.util.LinkedHashMap<>();
    private static final java.util.concurrent.ExecutorService worker =
        java.util.concurrent.Executors.newSingleThreadExecutor();
    public static boolean requestSoundAccess(Activity a, String fragment) {
        if (!"com.android.dialer.app.settings.SoundSettingsFragment".equals(fragment)
            || android.provider.Settings.System.canWrite(a)) return false;
        new android.app.AlertDialog.Builder(a)
            .setTitle("Sounds & vibration")
            .setMessage("Allow Phone to modify system settings to change ringtone and vibration. After allowing access, open Sounds & vibration again.")
            .setNegativeButton(android.R.string.cancel, null)
            .setPositiveButton("Open settings", (dialog, which) -> {
                try {
                    a.startActivity(new android.content.Intent(android.provider.Settings.ACTION_MANAGE_WRITE_SETTINGS,
                        android.net.Uri.parse("package:" + a.getPackageName())));
                } catch (android.content.ActivityNotFoundException | SecurityException e) {
                    android.widget.Toast.makeText(a, "Open Special app access in Settings", 1).show();
                }
            }).show();
        return true;
    }
    public static void attach(View root) {
        if (root == null) return;
        View grid = root.findViewById(0x7f090134);
        View field = root.findViewById(0x7f090143);
        if (grid == null || !(field instanceof android.widget.EditText)
            || !(grid.getParent() instanceof android.widget.LinearLayout)) return;
        grid.setVisibility(View.GONE);
        android.widget.LinearLayout parent = (android.widget.LinearLayout)grid.getParent();
        android.view.ViewGroup.LayoutParams p = parent.getLayoutParams();
        if (p != null) { p.height = -2; parent.setLayoutParams(p); }
        if (parent.getParent() instanceof android.widget.FrameLayout) {
            View frame = (View)parent.getParent();
            android.view.ViewGroup.LayoutParams fp = frame.getLayoutParams();
            if (fp != null) { fp.height = -2; frame.setLayoutParams(fp); }
        }
        new R77History(parent, (android.widget.EditText)field);
    }
    R77History(android.widget.LinearLayout parent, android.widget.EditText input) {
        digits = input;
        rows = new android.widget.LinearLayout(input.getContext());
        rows.setOrientation(1);
        parent.addView(rows, new android.widget.LinearLayout.LayoutParams(-1,-2));
        input.addTextChangedListener(this);
        android.content.Context ctx = input.getContext().getApplicationContext();
        worker.execute(() -> {
            java.util.LinkedHashMap<String,String> found = new java.util.LinkedHashMap<>();
            java.util.HashMap<String,String> labels = new java.util.HashMap<>();
            try (android.database.Cursor c = ctx.getContentResolver().query(
                android.provider.CallLog.Calls.CONTENT_URI,
                new String[]{"number","name","presentation"},null,null,"date DESC")) {
                while (c != null && c.moveToNext()) {
                    String n = c.getString(0);
                    if (c.getInt(2) != 1 || n == null
                        || !n.matches("[+]?[0-9 ()-]+")) continue;
                    String raw = android.telephony.PhoneNumberUtils.stripSeparators(n);
                    if (raw.length() >= 3) found.putIfAbsent(local(raw),raw);
                    if (!android.text.TextUtils.isEmpty(c.getString(1))) labels.putIfAbsent(local(raw),c.getString(1));
                }
            } catch (RuntimeException e) { return; }
            try (android.database.Cursor c=ctx.getContentResolver().query(
                android.provider.ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
                new String[]{"data1","display_name"},null,null,null)) {
                while(c!=null && c.moveToNext()){
                    String raw=c.getString(0);
                    if(raw==null || !raw.matches("[+]?[0-9 ()-]+"))continue;
                    raw=android.telephony.PhoneNumberUtils.stripSeparators(raw);
                    if(raw.length()<3)continue;
                    found.putIfAbsent(local(raw),raw);
                    if(!android.text.TextUtils.isEmpty(c.getString(1)))labels.put(local(raw),c.getString(1));
                }
            } catch (RuntimeException ignored) {}
            digits.post(() -> {names.putAll(labels);numbers.putAll(found); render();});
        });
    }
    static String local(String n) {
        if(n.startsWith("+972"))return "0"+n.substring(4);
        if(n.startsWith("00972"))return "0"+n.substring(5);
        return n;
    }
    void render() {
        rows.removeAllViews();
        String q = android.telephony.PhoneNumberUtils.stripSeparators(digits.getText().toString());
        if(q.length()<2 || q.contains("*") || q.contains("#"))return;
        java.util.LinkedHashSet<String> ordered = new java.util.LinkedHashSet<>();
        if (numbers.containsKey(local(q)))ordered.add(numbers.get(local(q)));
        ordered.addAll(numbers.values());
        for (String number : ordered) {
            if (!(number.startsWith(q) || local(number).startsWith(q) || local(number).equals(local(q))
                || q.startsWith("+972") && local(number).startsWith(local(q))))continue;
            android.widget.TextView row = new android.widget.TextView(digits.getContext());
            String display=names.get(local(number));
            row.setSingleLine(true);
            row.setEllipsize(android.text.TextUtils.TruncateAt.END);
            row.setText(display==null ? number : number+"  ·  "+display);
            row.setTextDirection(View.TEXT_DIRECTION_LTR);
            row.setTextSize(18);
            row.setGravity(android.view.Gravity.CENTER);
            row.setFocusable(true);
            row.setClickable(true);
            row.setTextColor(digits.getTextColors());
            row.setBackgroundResource(android.R.drawable.list_selector_background);
            row.setOnFocusChangeListener((v,focused) -> {
                if(focused){row.setBackgroundColor(0xff12635e);row.setTextColor(0xffffffff);}
                else {row.setBackgroundResource(android.R.drawable.list_selector_background);row.setTextColor(digits.getTextColors());}
            });
            row.setOnClickListener(v -> {
                digits.requestFocus();
                digits.setText(number);
                digits.setSelection(digits.length());
            });
            rows.addView(row,new android.widget.LinearLayout.LayoutParams(-1,
                (int)(40*digits.getResources().getDisplayMetrics().density)));
            if(rows.getChildCount()==3)break;
        }
    }
    public void afterTextChanged(android.text.Editable e){render();}
    public void beforeTextChanged(CharSequence s,int a,int b,int c){}
    public void onTextChanged(CharSequence s,int a,int b,int c){}
}
''')

method('dialer/dialpadview/SpecialCharSequenceMgr','handleDeviceIdDisplay',lambda s:s.splitlines()[0]+'''
    .locals 1
    const-string v0, "*#06#"
    invoke-virtual {v0,p1}, Ljava/lang/String;->equals(Ljava/lang/Object;)Z
    move-result v0
    if-eqz v0, :other
    invoke-static {p0}, Lcom/android/incallui/R77Keys;->deviceInfo(Landroid/content/Context;)V
    :other
    return v0
.end method''')

# Replace the lock action only. Keep its low priority so conference controls win.
lock='incallui/incall/impl/ButtonController$LockScreenButtonController'
def recordLabel(s):
    assert '0x7f110218' in s and '0x7f080136' in s
    return s.replace('0x7f110218','0x7f1102e1').replace('0x7f080136','0x7f08013b').replace('const/4 v3, 0x0','const v3, 0x7f1102e1')
method(lock,'<init>',recordLabel)
method(lock,'onClick',lambda s:s.splitlines()[0]+'''
    .locals 0
    invoke-static {p1}, Lcom/android/incallui/R77Keys;->toggleRecord(Landroid/view/View;)V
    return-void
.end method''')
simple='incallui/incall/impl/ButtonController$SimpleNonCheckableButtonController'
method(simple,'setButton',lambda s:s.replace('    invoke-super {p0, p1}', '''    instance-of v0, p0, Lcom/android/incallui/incall/impl/ButtonController$LockScreenButtonController;
    if-eqz v0, :r77_normal
    invoke-static {p1}, Lcom/android/incallui/R77Keys;->bindRecord(Landroid/view/View;)V
    :r77_normal
    invoke-super {p0, p1}'''))
for event,callback in [('onCallAdded','onAdded'),('onCallRemoved','onRemoved'),('onUnbind','onDisconnected')]:
    args='' if event=='onUnbind' else 'p1'
    sig='' if event=='onUnbind' else 'Landroid/telecom/Call;'
    method('incallui/InCallServiceImpl',event,lambda s:insert(s,'    invoke-static {'+args+'}, Lcom/android/incallui/R77Keys;->'+callback+'('+sig+')V'))
