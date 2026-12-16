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
method('incallui/incall/impl/ButtonChooserFactory','createCommonMapping',
       lambda s:s.replace('const/16 v1, 0x11','const/16 v1, 0xf'))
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
