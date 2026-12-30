using System;
using System.IO;
using System.Windows.Forms;
using System.Drawing;
using Microsoft.Web.WebView2.WinForms;
using Microsoft.Web.WebView2.Core;
using System.Web.Script.Serialization;
using System.IO.Compression;
using System.Collections.Generic;
using System.Text.RegularExpressions;
class Verify : UserControl {
    WebView2 view = new WebView2();
    Label label = new Label();
    Panel strip = new Panel();
    Shell shell;
    bool browse;
    public string Id;
    public string Place="";
    public bool Done{get{return finished;}}
    Timer timer = new Timer { Interval=400 };
    bool busy;
    string candidate;
    readonly System.Diagnostics.Stopwatch stable=new System.Diagnostics.Stopwatch();
    void ResetLink(){
        candidate=null;
        stable.Reset();
        label.Text="Aguardando o botão de download do VikingFile…";
    }
    string page;
    bool manual;
    bool prompting;
    static bool Provider(Uri u){
        string h=u.Host.StartsWith("www.")?u.Host.Substring(4):u.Host;
        // No 1fichier, o arquivo é identificado pelo código depois da interrogação.
        if(h=="1fichier.com")return u.AbsolutePath.StartsWith("/")&&Regex.IsMatch(u.Query,@"^\?[a-z0-9]{5,}(&|$)",RegexOptions.IgnoreCase);
        return Array.IndexOf(new[]{"akirabox.to","rootz.so","datanodes.to","fileditchfiles.st","filekeeper.net","mocha.my"},h)>=0;
    }
    bool resolving,finished;
    int redirects;
    string expected;
    static bool Allowed(string value){
        Uri u;
        if(!Uri.TryCreate(value,UriKind.Absolute,out u))return false;
#if LOCALTEST
        return u.Host.StartsWith("127.0.0.") && u.Port==18731;
#else
        return u.Scheme=="https" && u.IsDefaultPort && u.UserInfo=="" && !u.IsLoopback && u.HostNameType==UriHostNameType.Dns;
#endif
    }
    // Captura automática nos sites em que o próprio usuário navega.
    const string Files=@"\.(?:zip|rar|7z|tar|tgz|txz|gz|xz|zst|pkg|fpkg|ffpkg|ffpfsc?|exfat|iso|img|bin|r\d\d|\d\d\d)$";
    const long MinSize=1048576;
    readonly HashSet<string> homes=new HashSet<string>();
    readonly HashSet<string> tried=new HashSet<string>();
    string known="";
    bool automatic=true,arrived,looking;
    // Botões que levam ao download gratuito, na ordem, por site. O captcha é sempre do usuário.
    // Cada passo é um seletor, um seletor que dispensa conferir o texto (!), um texto exato (=) ou uma expressão para o texto (~).
    static readonly Dictionary<string,string[]> Buttons=new Dictionary<string,string[]>{
        {"filekeeper.net",new[]{"button#download-button"}},
        {"rootz.so",new[]{"=Download"}},
        {"fileditchfiles.st",new[]{"!a.btn-main[download]"}},
        {"1fichier.com",new[]{"!button#dlw","!a.ok.btn-general[href]"}},
        // Mocha: o botão de link direto, que o site oferece para gerenciadores de download.
        {"mocha.my",new[]{"!main button:has(svg.lucide-box)"}},
        {"akirabox.to",new[]{"a#download"}},{"akirabox.com",new[]{"a#download"}},
        {"datanodes.to",new[]{@"~^\W*(continuar|continue)\W*$",@"~^\W*(download gr[aá]tis|free download)\b"}}};
    string[] button;
    int stage=-1;
    string shown;
    readonly Dictionary<int,int> used=new Dictionary<int,int>();
    int presses,rounds,ads;
    // Cliques que o site gasta com anúncio antes de atender. O Mocha avisa na página que são dois.
    int spare=1;
    bool adPress;
    DateTime lastPress=DateTime.MinValue,counted=DateTime.MinValue;   // counted: última vez que a contagem do site andou.
    // Há captcha esperando resposta? O selo do reCAPTCHA invisível não pede nada do usuário.
    const string Captcha=@"(()=>{const real=e=>!e.closest('.grecaptcha-badge');
            const fields=[...document.querySelectorAll('[name=cf-turnstile-response],[name=g-recaptcha-response],[name=h-captcha-response]')].filter(real);
            const widget=[...document.querySelectorAll('.cf-turnstile,.g-recaptcha,.h-captcha,iframe[src*=""challenges.cloudflare.com""],iframe[src*=""hcaptcha.com""],iframe[src*=""/recaptcha/""]')].some(real);
            return fields.some(f=>!f.value)||widget&&!fields.length||/^(just a moment|um momento)/i.test(document.title);})()";
    // Diz se o botão pode ser usado: 'ready', 'captcha' (falta resolver) ou null. Com go, clica se estiver pronto.
    const string ButtonState=@"((q,go)=>{if(!q)return null;
            let b=null;
            if(q[0]==='='||q[0]==='~'){
                const fits=q[0]==='='?t=>t===q.slice(1):t=>new RegExp(q.slice(1),'i').test(t);
                const all=[...document.querySelectorAll(q[0]==='='?'button':'button,a,[role=button]')].filter(x=>x.getClientRects().length&&fits(x.innerText.trim()));
                const same=all.filter(x=>!all.some(y=>y!==x&&y.contains(x)));
                if(same.length===1)b=same[0];
            }else b=document.querySelector(q.replace(/^!/,''));
            if(!b)return null;
            const s=getComputedStyle(b);
            if(b.disabled&&b.getClientRects().length&&/\u23F3/.test(b.innerText))return 'espera '+b.innerText.trim();
            if(!b.getClientRects().length||s.visibility==='hidden'||s.pointerEvents==='none'||Number(s.opacity)===0||b.disabled||
               b.matches('[aria-disabled=true],[aria-busy=true]')||b.closest('[hidden],[inert]')||
               q[0]!=='~'&&q[0]!=='!'&&!/download/i.test(b.innerText)||/premium|wait|aguarde/i.test(b.innerText))return null;
            if("+Captcha+@")return 'captcha';
            if(go)b.click();
            return 'ready '+b.innerText.trim();})";
    string blocked,opened;
    int strays;
    DateTime lastDownload=DateTime.MinValue;
    Button blockedButton,shield;
    // As duas abas usam o mesmo perfil e o mesmo bloqueador.
    static CoreWebView2BrowserExtension adblock;
    static System.Threading.Tasks.Task<CoreWebView2Environment> environment;
    static System.Threading.Tasks.Task shielding;
    static event Action ShieldChanged;
    string mine; // Endereço aberto pelo próprio aplicativo.
    void ShowShield(){
        if(IsDisposed)return;
        shield.Enabled=adblock!=null;
        shield.Text=adblock==null?"Sem bloqueador":adblock.IsEnabled?"Anúncios bloqueados":"Anúncios liberados";
        shield.ForeColor=adblock!=null&&adblock.IsEnabled?Theme.Green:Theme.Text;
    }
    static string SiteOf(string host){
        var p=host.ToLowerInvariant().Split('.');
        int n=p.Length;
        if(n<3)return host.ToLowerInvariant();
        int keep=p[n-1].Length==2&&p[n-2].Length<=3?3:2;
        return string.Join(".",p,n-keep,keep);
    }
    bool Home(Uri u){return u!=null && homes.Contains(SiteOf(u.Host));}
    // Servidores que entregam o arquivo sem o nome dele no endereço.
    static bool Gateway(Uri u){
        return Regex.IsMatch(u.Host,@"^(tunnel\d+\.dlproxy\.uk|edge\d+\.fetchio\.cc|a-[a-z0-9-]+\.1fichier\.com)$",RegexOptions.IgnoreCase);
    }
    // Servidor de arquivos do 1fichier.
    bool once,catalog;
    static bool Ticket(Uri u){
#if LOCALTEST
        return u.Host=="127.0.0.3";
#else
        return Regex.IsMatch(u.Host,@"^a-[a-z0-9-]+\.1fichier\.com$",RegexOptions.IgnoreCase);
#endif
    }
    static string Plain(string text){return Regex.Replace(text.ToLowerInvariant(),@"[\W_]+","");}
    static bool IsFile(string name){return Regex.IsMatch(name,Files,RegexOptions.IgnoreCase);}
    // O nome do arquivo aparece no título, no cabeçalho ou no endereço da página do usuário.
    bool Named(string name){
        string stem=Plain(Path.GetFileNameWithoutExtension(name));
        if(stem.Length>24)stem=stem.Substring(0,24);
        return stem.Length>=5 && known.Contains(stem);
    }
    static string LinkName(Uri u){
        string last=Uri.UnescapeDataString(u.AbsolutePath);
        last=last.Substring(last.LastIndexOf('/')+1);
        if(IsFile(last))return last;
        var m=Regex.Match(Uri.UnescapeDataString(Uri.UnescapeDataString(u.Query)),"filename\\*?=(?:UTF-8'')?\"?([^\"&;]+)",RegexOptions.IgnoreCase);
        return m.Success&&IsFile(m.Groups[1].Value.Trim())?m.Groups[1].Value.Trim():"";
    }
    static bool FileLike(Uri u){return Gateway(u)||LinkName(u)!="";}
    bool Sure(string name,long size,Uri from){
        if(!IsFile(name)||!Home(view.Source))return false;
        if(size>0&&size<MinSize)return false;
        return Home(from)||Gateway(from)||Named(name);
    }
    void Say(string text){shell.Out(this,text);}
    void Tone(bool error){beats=0;flash.Stop();label.BackColor=Theme.Back;label.ForeColor=error?Theme.Soft:Theme.Text;strip.BackColor=error?Theme.Orange:Theme.Green;}
    // Duas piscadas lentas na barra de avisos, para o aviso ser notado sem incomodar.
    readonly System.Windows.Forms.Timer flash=new System.Windows.Forms.Timer{Interval=380};
    int beats;
    Color glow;
    // Só gasta as piscadas quando a aba está à vista.
    void Beat(){
        if(!shell.Showing(this))return;
        bool on=beats%2==0&&beats>0;
        label.BackColor=on?glow:Theme.Back;label.ForeColor=on?Theme.Back:Theme.Text;
        if(--beats<=0)flash.Stop();
    }
    bool called;
    void Call(){if(called||browse||finished||IsDisposed)return;called=true;shell.Attention(this);}
    public bool Called{get{return called;}}
    public void FocusPage(){if(view.CoreWebView2!=null)view.Focus();}
    // Todo aviso novo pisca duas vezes. O mesmo aviso repetido, ou só com outro número, não pisca de novo.
    string said;
    DateTime saidAt=DateTime.MinValue;
    void Hint(string text){Tell(text,false);}
    void Tell(string text,bool error){
        if(text==Browsing){
            // Texto de fundo: não pisca e não apaga um aviso recente.
            if(said!=null&&(beats>0||(DateTime.UtcNow-saidAt).TotalSeconds<8))return;
            Tone(false);label.Text=text;said=null;return;
        }
        string key=Regex.Replace(text,@"\d+","");
        if(key==said){if(label.Text!=text)label.Text=text;return;}
        Tone(error);label.Text=text;
        said=key;saidAt=DateTime.UtcNow;glow=error?Theme.Orange:Theme.Green;
        beats=4;flash.Start();Beat();
    }
    const string Browsing="Navegue à vontade. Clique no link de um servidor compatível e o download começa sozinho no aplicativo.";
    const string Waiting="Resolva a verificação do site, se houver. O download começa sozinho quando o arquivo aparecer.";
    void Block(string uri){
        if((DateTime.UtcNow-lastPress).TotalSeconds<5)adPress=true;
        blocked=uri;blockedButton.Enabled=true;
        Hint("Janela de anúncio bloqueada: "+new Uri(uri).Host+". Pode continuar normalmente.");
        Say("BLOCKED "+new Uri(uri).Host);
    }
    void OpenBlocked(){
        if(blocked==null||finished||prompting||view.CoreWebView2==null)return;
        opened=blocked;blocked=null;blockedButton.Enabled=false;
        homes.Add(SiteOf(new Uri(opened).Host));
        mine=opened;view.CoreWebView2.Navigate(opened);
    }
    async void ToggleShield(){
        if(adblock==null||finished||prompting)return;
        try{
            await adblock.EnableAsync(!adblock.IsEnabled);
            if(ShieldChanged!=null)ShieldChanged();
            Navigate(0);
        }catch(Exception){Hint("Não foi possível mudar o bloqueio de anúncios.");}
    }
    // O pacote é copiado uma vez para uma pasta fixa, pois a do executável muda a cada abertura.
    async System.Threading.Tasks.Task LoadShield(string data,CoreWebView2Profile profile){
        try{
            string zip=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"ubol.zip");
            if(!File.Exists(zip))return;
            string version;
            using(var z=ZipFile.OpenRead(zip))using(var t=new StreamReader(z.GetEntry("manifest.json").Open()))
                version=Regex.Match(t.ReadToEnd(),"\"version\"\\s*:\\s*\"([0-9.]+)\"").Groups[1].Value;
            string name="ubol-"+version,target=Path.Combine(data,name),mark=Path.Combine(data,"ubol.txt");
            if(!Directory.Exists(target)){
                string partial=Path.Combine(data,"ubol-"+Guid.NewGuid().ToString("N"));
                await System.Threading.Tasks.Task.Run(()=>{ZipFile.ExtractToDirectory(zip,partial);Directory.Move(partial,target);});
            }
            string id=File.Exists(mark)?File.ReadAllText(mark):"";
            foreach(var e in await profile.GetBrowserExtensionsAsync()){
                if(id==version+" "+e.Id)adblock=e;
                else if(id.EndsWith(" "+e.Id))await e.RemoveAsync();
            }
            if(adblock==null){
                adblock=await profile.AddBrowserExtensionAsync(target);
                File.WriteAllText(mark,version+" "+adblock.Id);
            }
            if(!adblock.IsEnabled)await adblock.EnableAsync(true);
#if LOCALTEST
            Say("SHIELD "+adblock.Name+" "+adblock.IsEnabled);
#endif
        }catch(Exception error){adblock=null;System.Diagnostics.Debug.WriteLine(error.Message);
#if LOCALTEST
            Say("SHIELD ERRO "+error.Message);
#endif
        }
    }
    // Uma vez por página. Só repete, uma única vez, se o clique abriu um captcha que o usuário resolveu
    // ou se resultou apenas em um anúncio bloqueado.
    async System.Threading.Tasks.Task Press(System.Collections.IList states,int gen){
        // O passo mais adiantado que está na página.
        string state=null;int now=stage;
        for(int i=states.Count-1;i>=0&&state==null;i--){state=states[i] as string;if(state!=null)now=i;}
        if(state==null){ready.Reset();return;}
        if(now!=stage){
            used[stage]=presses;stage=now;ready.Reset();adPress=false;
            if(!used.TryGetValue(stage,out presses))presses=0;
        }
        // Um texto que muda, como uma contagem, ainda não está pronto.
        bool moved=state!=shown;
        if(moved){shown=state;ready.Reset();}
        if(state.StartsWith("espera ")){
            ready.Reset();
            if(moved)counted=DateTime.UtcNow;
            // O site respondeu ao clique com outra espera: depois dela, clica de novo, até 3 vezes no total.
            // Espera longa, como a de uma hora entre downloads: o aplicativo volta no horário.
            var left=Regex.Match(state,@"(\d{1,6})\s*$");
            if(left.Success&&int.Parse(left.Groups[1].Value)>180){Result("PAUSE "+left.Groups[1].Value);return;}
            if(presses!=0&&rounds<2){rounds++;presses=0;}
            Hint("O site pede uma espera antes de liberar. O app clica sozinho quando terminar.");
            return;
        }
        if(state=="captcha"){
            ready.Reset();
            if(presses==1)presses=-1;
            Hint("Resolva a verificação do site. Depois o app clica em baixar sozinho.");
            return;
        }
        if(presses>0&&ads<spare&&adPress&&(DateTime.UtcNow-lastPress).TotalSeconds>4){ads++;presses=-1;}
        if(presses>0)return;
        if(!ready.IsRunning){ready.Restart();return;}
        if(ready.ElapsedMilliseconds<1500)return;
        string q=new JavaScriptSerializer().Serialize(button[stage]);
        presses=presses<0?2:1;adPress=false;lastPress=DateTime.UtcNow;
        Hint("Botão de download acionado. Se nada acontecer, clique nele você mesmo.");
        await view.CoreWebView2.ExecuteScriptAsync(ButtonState+"("+q+",true)");
    }
    readonly System.Diagnostics.Stopwatch ready=new System.Diagnostics.Stopwatch();
    // Procura na página um link pronto para o arquivo ou o botão conhecido do site. Não toca na verificação.
    async void Look(){
        if(looking||IsDisposed||finished||prompting||!Home(view.Source))return;
        looking=true;int gen=generation;
        try{
            string json=await view.CoreWebView2.ExecuteScriptAsync(@"(()=>{if(document.readyState==='loading')return null;
            const links=[];
            for(const a of document.querySelectorAll('a[href]')){
                if(a.protocol!==location.protocol||a.href.split('#')[0]===location.href.split('#')[0])continue;
                const s=getComputedStyle(a);
                if(!a.getClientRects().length||s.visibility==='hidden'||s.pointerEvents==='none'||Number(s.opacity)===0)continue;
                if(a.matches('[disabled],[aria-disabled=true],[aria-busy=true]')||a.closest('[hidden],[inert]'))continue;
                if(/(^|[^a-z])(abuse|report|dmca|denunci\w*)([^a-z]|$)/i.test(a.hostname+a.pathname.split('/').slice(0,-1).join('/')+' '+a.innerText))continue;
                links.push(a.href);if(links.length>=400)break;
            }
            const heads=[...document.querySelectorAll('h1,h2')].slice(0,8).map(h=>h.innerText).join(' ');
            return {links:[...new Set(links)],text:(document.title+' '+heads+' '+decodeURI(location.href)).slice(0,6000),captcha:"+Captcha+",button:("+new JavaScriptSerializer().Serialize(button??new string[0])+").map(q=>"+ButtonState+"(q))};})()");
            if(IsDisposed||finished||prompting||gen!=generation||json==null||json=="null")return;
            var page=new JavaScriptSerializer{MaxJsonLength=8000000}.Deserialize<Dictionary<string,object>>(json);
            if(!(bool)page["captcha"])captchaSince=DateTime.MinValue;
            else if(captchaSince==DateTime.MinValue)captchaSince=DateTime.UtcNow;
            string text=Plain((string)page["text"]);
            if(!known.Contains(text))known=(known+" "+text);
            if(known.Length>60000)known=known.Substring(known.Length-60000);
            if(!automatic)return;
            var states=(System.Collections.IList)page["button"];
            // O endereço do botão não trouxe o arquivo em 10 segundos: tenta o clique.
            if(Trying()&&captchaSince==DateTime.MinValue&&(DateTime.UtcNow-direct).TotalSeconds>10&&Fall())return;
            if(clicking&&Steps()){await Press(states,gen);return;}
            // O botão conhecido do site vale mais que um link adivinhado pelo nome.
            // Vale para cada passo: há sites que recusam o link aberto sem o clique na página.
            if(button!=null&&!LinkButton()&&Steps())
                for(int i=states.Count-1;i>=0;i--)if(states[i]!=null){
                    if(i==stage&&presses!=0)break;
                    await Press(states,gen);return;
                }
            var found=new List<string>();var others=new List<Uri>();
            foreach(object o in (System.Collections.IEnumerable)page["links"]){
                Uri u;
                if(!Allowed((string)o)||!Uri.TryCreate((string)o,UriKind.Absolute,out u)||!FileLike(u))continue;
                // Na mesma página do site, um endereço com nome de arquivo costuma ser outra página.
                if(string.Equals(u.Host,view.Source.Host,StringComparison.OrdinalIgnoreCase)&&!Regex.IsMatch(u.AbsolutePath,"^/(d|dl|get|download)/",RegexOptions.IgnoreCase))continue;
                if(Home(u)||Gateway(u)||Named(LinkName(u)))found.Add(u.AbsoluteUri);else others.Add(u);
            }
            // Outros arquivos no mesmo servidor, como as partes de um conjunto: a escolha é do usuário.
            if(found.Count==1)foreach(Uri u in others)if(SiteOf(u.Host)==SiteOf(new Uri(found[0]).Host))found.Add(u.AbsoluteUri);
            if(found.Count!=1){
                candidate=null;stable.Reset();
                if(found.Count>1){Hint("Há "+found.Count+" arquivos nesta página. Clique no que você quer baixar.");Call();}
                else if(Steps())await Press(states,gen);
                return;
            }
            if(tried.Contains(found[0]))return;
            if(candidate!=found[0]){candidate=found[0];stable.Restart();Hint("Arquivo encontrado. Iniciando…");return;}
            if(stable.ElapsedMilliseconds<1500)return;
            tried.Add(candidate);
            if(LinkButton())direct=DateTime.UtcNow;
            view.CoreWebView2.Navigate(candidate);
        }catch(Exception){}finally{looking=false;}
    }
    // Botão que é um link: primeiro o endereço dele, que vai direto ao arquivo. O clique é a reserva.
    DateTime direct=DateTime.MinValue;
    bool clicking;
    bool LinkButton(){return button!=null&&button[0].StartsWith("a#");}
    bool Trying(){return direct!=DateTime.MinValue&&!clicking;}
    bool Fall(){
        if(!Trying()||finished||prompting)return false;
        clicking=true;Navigate(1);return true;
    }
    // A página aberta é do site dos botões, no mesmo domínio ou em outro que usa os mesmos passos.
    bool Steps(){
        string here=SiteOf(view.Source.Host);string[] same;
        return here==SiteOf(new Uri(page).Host)||button!=null&&Buttons.TryGetValue(here,out same)&&string.Join("\n",same)==string.Join("\n",button);
    }
    bool returning;
    // Um anúncio que tomou a página: volta para o site do usuário.
    void Return(string uri){
        Block(uri);
        if(++strays>4){Hint("O site insiste em abrir anúncios. Use Link original ou o botão Navegador do app.");return;}
        if(view.CoreWebView2.CanGoBack){returning=true;view.CoreWebView2.GoBack();}else view.CoreWebView2.Navigate(page);
    }
    int generation;
    FlowLayoutPanel bar=new FlowLayoutPanel();
    Button back;
    Button ActionButton(string title,Action action){
        var b=new FlatButton {Text=title,AutoSize=true,Height=34,FlatStyle=FlatStyle.Flat,Cursor=Cursors.Hand,
            BackColor=Theme.Button,ForeColor=Theme.Text,Font=Theme.Font(10),UseCompatibleTextRendering=true,
            Padding=new Padding(8,1,8,1),Margin=new Padding(0,0,8,0)};
        b.Click+=(s,e)=>action();
        bar.Controls.Add(b);return b;
    }
    public void Go(string url){page=Local(url);opened=null;strays=0;Navigate(1);}
    static string Local(string url){
#if LOCALTEST
        return "http://127.0.0.1:18731"+new Uri(url).AbsolutePath;
#else
        return url;
#endif
    }
    public static bool Allowed0(string url){
#if LOCALTEST
        return true;
#else
        return Allowed(url);
#endif
    }
    // Páginas comuns dos servidores, que não são de arquivo.
    static bool Plainly(Uri u){
        return Regex.IsMatch(u.AbsolutePath,@"^/(login|logout|sign-?(in|up)|register|account|dashboard|premium|pricing|plans?|upload|faq|help|support|contact|about|terms|tos|privacy|dmca|report|abuse|blog|news|api|search|category)([/.]|$)",RegexOptions.IgnoreCase);
    }
    // Página de um servidor que o aplicativo sabe baixar.
    static bool IsLink(Uri u){
#if LOCALTEST
        return u.Host=="127.0.0.4"&&!Plainly(u);
#else
        return Trusted(u)&&u.PathAndQuery.Length>1&&!Plainly(u);
#endif
    }
    void Send(Uri u){
        Say("LINK "+u.AbsoluteUri);
        Hint("Link capturado! Iniciando no aplicativo…");
    }
    public void Note(string text){
        bool failed=text.StartsWith("Não foi possível");
        said=null;
        Tell(failed?text:text+"  Pode continuar navegando.",failed);
    }
    // Popup pedido por um clique: só abre se for um link que está na página.
    async void Popup(string uri){
        try{
            string found=await view.CoreWebView2.ExecuteScriptAsync("[...document.querySelectorAll('a[href]')].some(a=>a.href==="+new JavaScriptSerializer().Serialize(uri)+"&&a.getClientRects().length>0)");
            if(IsDisposed)return;
            if(found=="true"){mine=uri;view.CoreWebView2.Navigate(uri);}else Block(uri);
        }catch(Exception){}
    }
    public void Navigate(int step){
        var w=view.CoreWebView2;
        if(w==null || finished || prompting)return;
        generation++;timer.Stop();resolving=false;busy=false;redirects=0;strays=0;presses=0;adPress=false;stage=-1;shown=null;used.Clear();ready.Reset();rounds=0;ads=0;ResetLink();
        Tone(false);said=null;
        label.Text="Carregando…";
        if(step<0 && w.CanGoBack)w.GoBack();
        else if(step==0 && (manual||Trusted(view.Source)))w.Reload();
        else {mine=new Uri(page).AbsoluteUri;w.Navigate(page);}
    }
    void ShowError(string text){
        generation++;timer.Stop();resolving=false;finished=false;busy=false;
        Tell(text+"  •  Sem nova tentativa automática.",true);
        Say("WAIT "+text);
        if(!browse){called=true;shell.Attention(this);}
    }
    void Result(string message){
        if(finished||IsDisposed)return;
        // O link do site é válido, mas o servidor do arquivo está ocupado: o aplicativo tenta mais tarde.
        bool busy=!manual&&resolving&&Regex.IsMatch(message,"^HTTP (429|503|509) ");
        bool pause=message.StartsWith("PAUSE "),gone=message=="GONE";
        if(!message.StartsWith("FILE ")&&!busy&&!pause&&!gone){
            string error=message.StartsWith("HTTP ")? "HTTP "+message.Split(' ')[1]+" no site":
              message.StartsWith("PAGE")?"O destino abriu outra página":
              message=="INVALID"?"O destino não é um arquivo HTTPS válido":
              message=="TIMEOUT"?"O site demorou para responder":"Falha de navegação";
            ShowError(error);return;
        }
        finished=true;timer.Stop();generation++;
        Hint(gone?"Este link venceu ou foi removido do site.":pause?"O site pede uma espera entre downloads. O aplicativo volta sozinho no horário.":busy?"O servidor do arquivo está ocupado. O aplicativo tenta de novo sozinho.":"Arquivo identificado. Validando a transferência…");
        Say(busy?"BUSY "+redirects+" "+expected:message);
        shell.Finished(this);
    }
    // O arquivo já foi recusado antes: a próxima tentativa é do usuário.
    public void Manual(string error){
        automatic=false;trouble=error;
        Say("WAIT "+error);
        Call();
    }
    public static bool Trusted(Uri u){
#if LOCALTEST
        if(u!=null&&u.Host=="127.0.0.1"&&u.AbsolutePath.StartsWith("/f/viking"))return true;
#endif
        return u!=null && u.Scheme=="https" && u.IsDefaultPort && u.UserInfo=="" &&
          (Provider(u)|| (u.Host=="vik1ngf1le.online" || u.Host=="vikingfile.com" || u.Host=="www.vikingfile.com") && u.AbsolutePath.StartsWith("/f/"));
    }
    [STAThread] static int Main(){
        Console.InputEncoding=new System.Text.UTF8Encoding(false);Console.OutputEncoding=new System.Text.UTF8Encoding(false);
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        var shell=new Shell();
        Application.Run();
        GC.KeepAlive(shell);
        return 0;
    }
    public Verify(Shell owner,string url,bool sites,string id){
        shell=owner;browse=sites;Id=id;
        flash.Tick+=(s,e)=>Beat();
        manual=browse||Provider(new Uri(url));
        once=!browse&&SiteOf(new Uri(url).Host)=="1fichier.com";
        catalog=!browse&&SiteOf(new Uri(url).Host)=="mocha.my";
        if(catalog)spare=2;
        if(!browse)Buttons.TryGetValue(SiteOf(new Uri(url).Host),out button);
        page=Local(url);mine=new Uri(page).AbsoluteUri;
        homes.Add(SiteOf(new Uri(page).Host));
        Place=new Uri(url).Host;
        Dock=DockStyle.Fill;BackColor=Theme.Card;
        var hints=new Panel{Dock=DockStyle.Top,Height=38,BackColor=Theme.Back};
        strip.Dock=DockStyle.Left;strip.Width=4;
        label.Dock=DockStyle.Fill;label.Font=Theme.Font(11);label.UseCompatibleTextRendering=true;
        label.TextAlign=ContentAlignment.MiddleLeft;label.Padding=new Padding(12,0,8,0);label.AutoEllipsis=true;
        hints.Controls.Add(label);hints.Controls.Add(strip);
        Hint(browse?Browsing:manual?Waiting:"Faça a verificação do site. Aguarde a conclusão.");
        view.Dock=DockStyle.Fill;view.DefaultBackgroundColor=Theme.Back;
        Controls.Add(view);Controls.Add(hints);
        bar.Dock=DockStyle.Top;bar.Height=50;bar.Padding=new Padding(12,8,0,0);bar.BackColor=Theme.Card;bar.WrapContents=false;bar.Enabled=false;
        back=ActionButton("Voltar",()=>Navigate(-1));back.Enabled=false;
        ActionButton("Recarregar",()=>Navigate(0));
        ActionButton(browse?"Início do site":"Link original",()=>Navigate(1));
        blockedButton=ActionButton("Abrir janela bloqueada",OpenBlocked);blockedButton.Enabled=blockedButton.Visible=false;
        blockedButton.EnabledChanged+=(s,e)=>blockedButton.Visible=blockedButton.Enabled&&manual;
        shield=ActionButton("Sem bloqueador",ToggleShield);shield.Enabled=false;
        Controls.Add(bar);
        ShieldChanged+=ShowShield;
        Load+=Init;
        patience.Tick+=(s,e)=>Watch();
        if(!browse)patience.Start();
    }
    readonly Timer patience=new Timer{Interval=500};
    readonly DateTime created=DateTime.UtcNow;
    DateTime loadedAt=DateTime.MinValue,captchaSince=DateTime.MinValue;
    // Só chama o usuário quando o automático não tem mais o que fazer.
    void Watch(){
        if(called||finished||prompting)return;
        var now=DateTime.UtcNow;
        double limit;DateTime since;
        if(loadedAt==DateTime.MinValue){since=created;limit=30;}             // A página não abriu.
        else if(captchaSince!=DateTime.MinValue){since=captchaSince;limit=6;} // Muitos se resolvem sozinhos em segundos.
        else if(Trying()){since=direct;limit=15;}
        else if(presses!=0){since=lastPress>loadedAt?lastPress:loadedAt;limit=button!=null&&button.Length>1?25:15;}
        else{since=loadedAt;limit=button==null?manual?6:12:button.Length>1?20:12;}              // Sem botão conhecido, o clique é do usuário.
        if(counted>since)since=counted;
        if((now-since).TotalSeconds>=limit)Call();
    }
    int steps;
    string trouble;
    void Ask(){
        if(trouble==null)Hint(Waiting);
        else Tell(trouble+"  •  Tente pelo botão do site.",true);
    }
    protected override void Dispose(bool disposing){
        if(disposing){timer.Dispose();patience.Dispose();flash.Dispose();ShieldChanged-=ShowShield;}
        base.Dispose(disposing);
    }
    async void Init(object sender,EventArgs args){
        try{
            string data=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"TurboPC");
#if LOCALTEST
            data=Environment.GetEnvironmentVariable("PDU_TESTE");
#endif
            Directory.CreateDirectory(data);
            if(environment==null)environment=CoreWebView2Environment.CreateAsync(null,Path.Combine(data,"VikingWeb"),new CoreWebView2EnvironmentOptions{AreBrowserExtensionsEnabled=true,
                // Fora da tela a página continua sendo desenhada, para a validação andar em segundo plano.
                AdditionalBrowserArguments="--disable-features=CalculateNativeWinOcclusion"});
            var env=await environment;
            if(IsDisposed)return;
            await view.EnsureCoreWebView2Async(env);
            if(shielding==null)shielding=LoadShield(data,view.CoreWebView2.Profile);
            await shielding;
            if(IsDisposed)return;
            ShowShield();
            var web=view.CoreWebView2;
            bar.Enabled=true;
            web.HistoryChanged+=(s,e)=>back.Enabled=web.CanGoBack;
            web.Settings.AreDefaultContextMenusEnabled=browse;
            web.Settings.IsPasswordAutosaveEnabled=false;
            web.Settings.IsGeneralAutofillEnabled=false;
            web.NewWindowRequested+=(s,e)=>{
                e.Handled=true;
                if(browse){
                    string to=Secure(e.Uri);
                    if(!Allowed(to))return;
                    Uri t=new Uri(to);
                    if(!e.IsUserInitiated)Block(to);
                    else if(IsLink(t))Send(t);
                    else if(SiteOf(t.Host)==SiteOf(view.Source.Host))BeginInvoke(new Action(()=>{mine=t.AbsoluteUri;web.Navigate(mine);}));
                    else BeginInvoke(new Action(()=>Popup(e.Uri)));
                    return;
                }
                if(!manual||finished||prompting||!Allowed(e.Uri))return;
                Uri u=new Uri(e.Uri);
                if((e.IsUserInitiated||(DateTime.UtcNow-lastPress).TotalSeconds<5) && (Home(u)||Provider(u)||FileLike(u)))
                    BeginInvoke(new Action(()=>{if(!finished&&!prompting)web.Navigate(u.AbsoluteUri);}));
                else Block(e.Uri);
            };
            web.PermissionRequested+=(s,e)=>e.State=CoreWebView2PermissionState.Deny;
            web.DownloadStarting+=(s,e)=>{
                e.Cancel=true;
                e.Handled=true;
                if(browse){
                    string file=e.DownloadOperation.Uri;
                    lastDownload=DateTime.UtcNow;
                    if(Allowed(file)&&!e.DownloadOperation.MimeType.ToLowerInvariant().Contains("html"))Send(new Uri(file));
                    else Hint("Este arquivo só pode ser baixado pelo navegador comum.");
                    return;
                }
                if((!manual&&!resolving)||finished||prompting)return;
                lastDownload=DateTime.UtcNow;
                var op=e.DownloadOperation;
                string final=op.Uri;
                if(!Allowed(final)||op.MimeType.ToLowerInvariant().Contains("html")){if(Trying())BeginInvoke(new Action(()=>Fall()));else Result("INVALID");return;}
                if(manual){
                    string n=Path.GetFileName(e.ResultFilePath);
                    string sz=op.TotalBytesToReceive>0?(op.TotalBytesToReceive.GetValueOrDefault()/1048576.0).ToString("N1")+" MiB":"Tamanho desconhecido";
                    string msg=n+"\n"+sz+"\n"+new Uri(final).Host+"\n\nÉ o arquivo escolhido? Continuar no PlayDownUnlocker?";
                    string reply="FILE "+redirects+" "+op.TotalBytesToReceive.GetValueOrDefault()+" "+final;
                    if(Sure(n,(long)op.TotalBytesToReceive.GetValueOrDefault(),new Uri(final))){Result(reply);return;}
#if LOCALTEST
                    Say("ASK "+n);return;
#else
                    prompting=true;shell.Attention(this);
                    BeginInvoke(new Action(()=>{
                    var choice=MessageBox.Show(this,msg,"Confirmar arquivo",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2);
                    prompting=false;
                    if(choice==DialogResult.Yes)Result(reply);
                    else Hint(Waiting);
                    }));
                    return;
#endif
                }
                Result("FILE "+redirects+" "+op.TotalBytesToReceive.GetValueOrDefault()+" "+final);
            };
            // Depois do captcha, o Mocha responde à própria página com o link para gerenciadores.
            if(catalog)web.WebResourceResponseReceived+=async(s,e)=>{
                Uri t;
                // O site avisa que o link não existe mais: não há o que pedir ao usuário.
                if((e.Response.StatusCode==404||e.Response.StatusCode==410)&&Uri.TryCreate(e.Request.Uri,UriKind.Absolute,out t)&&Home(t)&&Regex.IsMatch(t.AbsolutePath,"^/api/shares/[^/]+$")){Result("GONE");return;}
                if(finished||prompting||e.Response.StatusCode!=200||!Uri.TryCreate(e.Request.Uri,UriKind.Absolute,out t)||!Home(t)||
                   !Regex.IsMatch(t.AbsolutePath,"^/api/shares/[^/]+/download$")||!t.Query.Contains("format=json"))return;
                try{
                    string body;
                    using(var r=new StreamReader(await e.Response.GetContentAsync()))body=await r.ReadToEndAsync();
                    if(IsDisposed||finished||prompting||body.Length>20000)return;
                    object file;
                    if(new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(body).TryGetValue("url",out file)&&Allowed(file as string))Result("FILE "+redirects+" 0 "+file);
                }catch(Exception error){System.Diagnostics.Debug.WriteLine(error.Message);}
            };
            if(once){
                // O 1fichier permite um download por vez: abrir o link aqui gastaria a vez do aplicativo.
                // Cancelar a navegação não basta, pois o pedido já teria saído. A resposta vazia impede o envio.
                web.AddWebResourceRequestedFilter("*",CoreWebView2WebResourceContext.Document);
                web.WebResourceRequested+=(s,e)=>{
                    Uri t;
                    if(!Uri.TryCreate(e.Request.Uri,UriKind.Absolute,out t)||!Allowed(e.Request.Uri)||!Ticket(t))return;
                    e.Response=web.Environment.CreateWebResourceResponse(null,204,"No Content","");
                    string ticket=e.Request.Uri;
                    BeginInvoke(new Action(()=>{if(!finished&&!prompting)Result("FILE "+redirects+" 0 "+ticket);}));
                };
            }
            web.NavigationStarting+=(s,e)=>{
                if(finished){e.Cancel=true;return;}
                if(browse){
                    if(e.Uri.StartsWith("http://")&&!Allowed(e.Uri)){
                        e.Cancel=true;string safe=Secure(e.Uri);
                        // Só troca uma vez: um site que volta para HTTP não entra em repetição.
                        if(!e.IsRedirected&&Allowed(safe))BeginInvoke(new Action(()=>{mine=safe;web.Navigate(safe);}));
                        else Hint("O site tentou abrir um endereço sem HTTPS.");
                        return;
                    }
                    if(!Allowed(e.Uri)){e.Cancel=true;return;}
                    Uri t=new Uri(e.Uri);
                    if(IsLink(t)&&t.AbsoluteUri!=mine){e.Cancel=true;Send(t);return;}
                    bool other=view.Source.Host!=""&&SiteOf(t.Host)!=SiteOf(view.Source.Host);
                    if(other&&!e.IsUserInitiated&&!e.IsRedirected&&t.AbsoluteUri!=mine&&e.NavigationKind==CoreWebView2NavigationKind.NewDocument){e.Cancel=true;Block(e.Uri);return;}
                    Place=t.Host;shell.Titled();
                    return;
                }
                if(manual){
                    if(!Allowed(e.Uri)){e.Cancel=true;return;}
                    steps++;
                    timer.Stop();
                    if(e.IsRedirected)redirects++;
                    Place=new Uri(e.Uri).Host;shell.Titled();
                    return;
                }
                if(resolving){
                    if(!Allowed(e.Uri)||(!e.IsRedirected && e.Uri!=expected)){e.Cancel=true;return;}
                    if(e.IsRedirected)redirects++;
                    expected=e.Uri;
                    return;
                }
#if LOCALTEST
                if(!Allowed(e.Uri))e.Cancel=true;
#else
                Uri u;
                if(!Uri.TryCreate(e.Uri,UriKind.Absolute,out u)||!Trusted(u))e.Cancel=true;
#endif
                ResetLink();
            };
            web.NavigationCompleted+=async(s,e)=>{
                if(browse){
                    if(!e.IsSuccess&&e.HttpStatusCode<400){
                        if(e.WebErrorStatus!=CoreWebView2WebErrorStatus.OperationCanceled&&e.WebErrorStatus!=CoreWebView2WebErrorStatus.ConnectionAborted)Hint("Não foi possível abrir a página. Tente Recarregar.");
                        return;
                    }
                    Hint(Browsing);
#if LOCALTEST
                    await Press0(web);
#endif
                    return;
                }
                if(manual){
                    if(finished||prompting)return;
                    // Um download encerra a navegação sem trocar de página.
                    if(!e.IsSuccess&&e.HttpStatusCode<400){
                        // Outra página ou um download que começou em seguida explica a interrupção.
                        int seen=generation,step=steps;
                        await System.Threading.Tasks.Task.Delay(1500);
                        if(finished||prompting||IsDisposed||seen!=generation||step!=steps)return;
                        if((DateTime.UtcNow-lastDownload).TotalSeconds<3){timer.Start();return;}
                    }
                    bool wall=false;
                    if(e.HttpStatusCode==403||e.HttpStatusCode==503){
                        // A verificação na entrada do site também responde com erro.
                        int seen=generation,step=steps;
                        for(int i=0;i<3&&!wall;i++){
                            if(i>0)await System.Threading.Tasks.Task.Delay(500);
                            if(finished||prompting||IsDisposed||seen!=generation||step!=steps)return;
                            wall=await web.ExecuteScriptAsync(Captcha)=="true";
                        }
                        if(finished||prompting||IsDisposed||seen!=generation||step!=steps)return;
                    }
                    // Uma página que veio de um formulário não aceita voltar: abre o endereço original.
                    bool back0=returning;returning=false;
                    if(back0&&!e.IsSuccess&&e.HttpStatusCode<400&&e.WebErrorStatus!=CoreWebView2WebErrorStatus.OperationCanceled){web.Navigate(page);return;}
                    if(e.HttpStatusCode>=400&&!wall&&Fall())return;
                    if(e.HttpStatusCode>=400&&!wall){Result("HTTP "+e.HttpStatusCode+" "+redirects);return;}
                    if(!e.IsSuccess&&!wall){
                        if(e.WebErrorStatus!=CoreWebView2WebErrorStatus.OperationCanceled)ShowError("Falha de navegação • "+e.WebErrorStatus);
                        else timer.Start();
                        return;
                    }
                    // O link original pode levar a outro domínio do próprio site.
                    if(!arrived){arrived=true;homes.Add(SiteOf(view.Source.Host));}
                    if(opened!=null){opened=null;homes.Add(SiteOf(view.Source.Host));}
                    if(!Home(view.Source)){Return(view.Source.AbsoluteUri);return;}
                    loadedAt=DateTime.UtcNow;captchaSince=DateTime.MinValue;
                    if(blocked==null)Ask();
                    timer.Start();
#if LOCALTEST
                    await Press0(web);
#endif
                    return;
                }
                if(finished)return;
                if(!resolving){
                    if(e.HttpStatusCode>=400)Result("HTTP "+e.HttpStatusCode+" "+redirects);
                    else if(e.IsSuccess && Trusted(view.Source)){loadedAt=DateTime.UtcNow;timer.Start();}
                    return;
                }
                int gen=generation;
                int status=e.HttpStatusCode;
                await System.Threading.Tasks.Task.Delay(1200);
                if(finished||IsDisposed||gen!=generation)return;
                if(status>=400)Result("HTTP "+status+" "+redirects);
                else if(e.IsSuccess)Result("PAGE "+status);
                else Result("NETWORK "+e.WebErrorStatus);
            };
            if(manual&&!browse)timer.Tick+=(s,e)=>Look();
            web.Navigate(page);
            if(manual)return;
            timer.Tick+=Poll;
            timer.Start();
        }catch(Exception){if(!IsDisposed)Say("ERROR");}
    }
    static string Secure(string url){
#if !LOCALTEST
        if(url.StartsWith("http://"))return "https://"+url.Substring(7);
#endif
        return url;
    }
#if LOCALTEST
    // Simula o clique do usuário na página de teste.
    async System.Threading.Tasks.Task Press0(CoreWebView2 web){
        await System.Threading.Tasks.Task.Delay(1200);
        if(!finished&&!IsDisposed)await web.CallDevToolsProtocolMethodAsync("Runtime.evaluate","{\"expression\":\"window.testar&&!sessionStorage.t&&(sessionStorage.t=1,testar())\",\"userGesture\":true}");
    }
#endif
    async void Poll(object sender,EventArgs args){
        if(busy||IsDisposed)return;
        busy=true;
        try{
#if !FIXTURE
            if(!Trusted(view.Source))return;
#endif
            string code=@"(()=>{let a=document.querySelector('a#download-link[href]');
            if(!a || !a.getClientRects().length || getComputedStyle(a).visibility==='hidden' || !a.getAttribute('href'))return null;
            if(document.readyState==='loading'||a.matches('[disabled],[aria-disabled=true],[aria-busy=true],.hidden')||
               a.closest('[hidden],[inert]')||getComputedStyle(a).pointerEvents==='none'||Number(getComputedStyle(a).opacity)===0||
               /^\s*(generating|preparing|please wait)/i.test(a.innerText)||a.getAttribute('href').trim().startsWith('#'))return null;
            if(a.protocol!=='https:' || a.href===location.href || a.pathname.startsWith('/fast-download/') || a.pathname.startsWith('/f/'))return null;
            return a.href;})()";
#if LOCALTEST
            code=code.Replace("https:", "http:");
#endif
            var json=await view.CoreWebView2.ExecuteScriptAsync(code);
            if(IsDisposed)return;
            if(json==null || json=="null"){ResetLink();return;}
            var target=new JavaScriptSerializer().Deserialize<string>(json);
#if !LOCALTEST
            Uri u;
            if(!Uri.TryCreate(target,UriKind.Absolute,out u)||u.Scheme!="https"||!u.IsDefaultPort||u.UserInfo!=""||u.IsLoopback||u.HostNameType!=UriHostNameType.Dns){ResetLink();return;}
#endif
            if(candidate!=target){candidate=target;stable.Restart();}
            long left=4000-stable.ElapsedMilliseconds;
            if(left>0){
                Hint("Link encontrado. Confirmando estabilidade por mais "+((left+999)/1000)+" s…");
                return;
            }
            timer.Stop();
            Hint("Verificando o destino do botão de download…");
            int gen=generation;resolving=true;
            expected=new Uri(target).AbsoluteUri;
            view.CoreWebView2.Navigate(expected);
            await System.Threading.Tasks.Task.Delay(45000);
            if(!finished&&!IsDisposed&&resolving&&gen==generation)Result("TIMEOUT");
        }catch(Exception){if(!IsDisposed)Result("ERROR");}finally{busy=false;}
    }
}


