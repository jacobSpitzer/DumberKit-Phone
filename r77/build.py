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
    public static boolean requestSoundAccess(Activity a, String fragment) {
        return R77History.requestSoundAccess(a, fragment);
    }
    private static final Handler queue = new Handler(Looper.getMainLooper());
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
                queue.postAtTime(pending, e.getDownTime() + ViewConfiguration.getLongPressTimeout());
            } else if (pending != null && pending.owner == a && pending.code == k
                    && e.getDownTime() == pending.start && pending.adjusted
                    && e.getEventTime() - pending.lastStep >= 250) {
                pending.run();
            }
            return true;
        }
        if (e.getAction() != KeyEvent.ACTION_UP) return false;
        R77Keys p = pending;
        if (p == null || p.owner != a || p.code != k) return true;
        if (!e.isCanceled() && a.hasWindowFocus() && !p.adjusted) {
            if (e.getEventTime() - p.start >= ViewConfiguration.getLongPressTimeout()) p.run();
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
            try (android.database.Cursor c = ctx.getContentResolver().query(
                android.provider.CallLog.Calls.CONTENT_URI,
                new String[]{"number","name","presentation"},null,null,"date DESC")) {
                while (c != null && c.moveToNext()) {
                    String n = c.getString(0);
                    if (c.getInt(2) != 1 || n == null || !android.text.TextUtils.isEmpty(c.getString(1))
                        || !n.matches("[+]?[0-9 ()-]+")) continue;
                    String raw = android.telephony.PhoneNumberUtils.stripSeparators(n);
                    if (raw.length() >= 3) found.putIfAbsent(local(raw),raw);
                }
            } catch (RuntimeException e) { return; }
            digits.post(() -> {numbers.putAll(found); render();});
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
        for (String number : numbers.values()) {
            if (!(number.startsWith(q) || local(number).startsWith(q)) || number.equals(q))continue;
            android.widget.TextView row = new android.widget.TextView(digits.getContext());
            row.setText(number);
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
