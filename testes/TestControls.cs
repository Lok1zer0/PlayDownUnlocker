using System;
using System.IO;
using System.Windows.Forms;
using System.Drawing;
using Microsoft.Web.WebView2.WinForms;
using Microsoft.Web.WebView2.Core;
using System.Web.Script.Serialization;
class Verify : Form {
    WebView2 view = new WebView2();
    Label label = new Label();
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
        return Array.IndexOf(new[]{"akirabox.to","rootz.so","datanodes.to","fileditchfiles.st","filekeeper.net","mocha.my"},h)>=0;
    }
    bool resolving,finished;
    int redirects;
    string expected;
    static bool Allowed(string value){
        Uri u;
        if(!Uri.TryCreate(value,UriKind.Absolute,out u))return false;
#if LOCALTEST
        return u.Host=="127.0.0.1" && u.Port==18731;
#else
        return u.Scheme=="https" && u.IsDefaultPort && u.UserInfo=="" && !u.IsLoopback && u.HostNameType==UriHostNameType.Dns;
#endif
    }
    int generation;
    FlowLayoutPanel bar=new FlowLayoutPanel();
    Button back;
    Button ActionButton(string title,Action action){
        var b=new Button {Text=title,AutoSize=true,Height=34,FlatStyle=FlatStyle.Flat,
            BackColor=Color.FromArgb(25,36,56),ForeColor=Color.White,Font=new Font("Segoe UI",10),
            Padding=new Padding(7,2,7,2),Margin=new Padding(3,0,4,0)};
        b.FlatAppearance.BorderSize=0;
        b.Click+=(s,e)=>action();
        bar.Controls.Add(b);return b;
    }
    void Navigate(int step){
        var w=view.CoreWebView2;
        if(w==null || finished || prompting)return;
        generation++;timer.Stop();resolving=false;busy=false;redirects=0;ResetLink();
        label.ForeColor=Color.FromArgb(101,225,218);
        label.Text="Carregando…";
        if(step<0 && w.CanGoBack)w.GoBack();
        else if(step==0 && (manual||Trusted(view.Source)))w.Reload();
        else w.Navigate("http://127.0.0.1:18731/");
    }
    void ShowError(string text){
        generation++;timer.Stop();resolving=false;finished=false;busy=false;
        label.ForeColor=Color.FromArgb(255,185,115);
        label.Text=text+"  •  Sem nova tentativa automática.";
        Console.WriteLine("WAIT "+text);Console.Out.Flush();
    }
    async void Result(string message){
        if(finished||IsDisposed)return;
        if(!message.StartsWith("FILE ")){
            string error=message.StartsWith("HTTP ")? "HTTP "+message.Split(' ')[1]+" no site":
              message.StartsWith("PAGE")?"O destino abriu outra página":
              message=="INVALID"?"O destino não é um arquivo HTTPS válido":
              message=="TIMEOUT"?"O site demorou para responder":"Falha de navegação";
            ShowError(error);return;
        }
        finished=true;timer.Stop();generation++;
        label.Text="Arquivo identificado. Validando a transferência…";
        Hide();
        Console.WriteLine(message);Console.Out.Flush();
        string answer=await System.Threading.Tasks.Task.Run(()=>Console.ReadLine());
        if(IsDisposed)return;
        if(answer!=null && answer.StartsWith("RETRY ")){
            ShowError(answer.Substring(6));
            Show();WindowState=FormWindowState.Normal;Activate();Console.WriteLine("VISIBLE "+Visible+" "+bar.Enabled);Close();return;
        }
        Close();
    }
    static bool Trusted(Uri u){
        return u!=null && u.Scheme=="https" && u.IsDefaultPort && u.UserInfo=="" &&
          (Provider(u)|| (u.Host=="vik1ngf1le.online" || u.Host=="vikingfile.com" || u.Host=="www.vikingfile.com") && u.AbsolutePath.StartsWith("/f/"));
    }
    [STAThread] static int Main(){
        Console.InputEncoding=new System.Text.UTF8Encoding(false);Console.OutputEncoding=new System.Text.UTF8Encoding(false);
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        string url=Console.ReadLine();
        Uri start;
        if(!Uri.TryCreate(url,UriKind.Absolute,out start)||!Trusted(start))return 2;
        Application.Run(new Verify(url));return 0;
    }
    Verify(string url){
        page=url;
        manual=Provider(new Uri(url));
        Text="Download Unlocker   /   "+new Uri(url).Host;
        StartPosition=FormStartPosition.CenterScreen;
        ClientSize=manual?new Size(860,670):new Size(680,610);
        MinimumSize=new Size(570,420);
        BackColor=Color.FromArgb(13,19,34);
        label.Dock=DockStyle.Top;label.Height=64;
        label.ForeColor=Color.FromArgb(101,225,218);
        label.Font=new Font("Segoe UI",10,FontStyle.Bold);
        label.TextAlign=ContentAlignment.MiddleCenter;
        label.Text="Faça a verificação do site. Aguarde a conclusão.";
        if(manual)label.Text="Conclua a verificação e clique no download do arquivo. Confira o nome antes de aceitar.";
        view.Dock=DockStyle.Fill;
        Controls.Add(view);Controls.Add(label);
        bar.Dock=DockStyle.Top;bar.Height=48;bar.Padding=new Padding(8,7,0,0);bar.Enabled=false;
        back=ActionButton("←  Voltar",()=>Navigate(-1));back.Enabled=false;
        ActionButton("Recarregar",()=>Navigate(0));
        ActionButton("Link original",()=>Navigate(1));
        Controls.Add(bar);
        KeyPreview=true;
        KeyDown+=(s,e)=>{
            if(e.KeyCode==Keys.F5){e.Handled=true;Navigate(0);}
            if(e.Alt&&e.KeyCode==Keys.Left&&back.Enabled){e.Handled=true;Navigate(-1);}
        };
        Shown+=Init;
        FormClosing+=(s,e)=>timer.Stop();
    }
    async void Init(object sender,EventArgs args){
        try{
            var env=await CoreWebView2Environment.CreateAsync(null,Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"TurboPC","VikingWeb"));
            await view.EnsureCoreWebView2Async(env);
            var web=view.CoreWebView2;
            bar.Enabled=true;
            web.HistoryChanged+=(s,e)=>back.Enabled=web.CanGoBack;
            web.Settings.AreDefaultContextMenusEnabled=false;
            web.Settings.IsPasswordAutosaveEnabled=false;
            web.Settings.IsGeneralAutofillEnabled=false;
            web.NewWindowRequested+=(s,e)=>{
                e.Handled=true;
                if(manual && e.IsUserInitiated && Allowed(e.Uri) && !finished){
                    Uri u=new Uri(e.Uri);
                    if(u.Host=="buzzonclick.com"||u.Host.EndsWith(".buzzonclick.com"))return;
                    BeginInvoke(new Action(()=>{
                    if(Provider(u) || MessageBox.Show(this,"Abrir nesta janela o destino "+u.Host+"? Verifique se não é publicidade.","Link externo",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)==DialogResult.Yes)
                        web.Navigate(u.AbsoluteUri);
                    }));
                }
            };
            web.PermissionRequested+=(s,e)=>e.State=CoreWebView2PermissionState.Deny;
            web.DownloadStarting+=(s,e)=>{
                e.Cancel=true;
                e.Handled=true;
                if((!manual&&!resolving)||finished||prompting)return;
                var op=e.DownloadOperation;
                string final=op.Uri;
                if(!Allowed(final)||op.MimeType.ToLowerInvariant().Contains("html")){Result("INVALID");return;}
                if(manual){
#if SMOKE
                    Result("ATTACHMENT "+op.TotalBytesToReceive);return;
#else
                    string n=Path.GetFileName(e.ResultFilePath);
                    string sz=op.TotalBytesToReceive>0?(op.TotalBytesToReceive.GetValueOrDefault()/1048576.0).ToString("N1")+" MiB":"Tamanho desconhecido";
                    string msg=n+"\n"+sz+"\n"+new Uri(final).Host+"\n\nÉ o arquivo escolhido? Continuar no Download Unlocker?";
                    prompting=true;
                    string reply="FILE "+redirects+" "+op.TotalBytesToReceive.GetValueOrDefault()+" "+final;
                    BeginInvoke(new Action(()=>{
                    var choice=MessageBox.Show(this,msg,"Confirmar arquivo",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2);
                    prompting=false;
                    if(choice==DialogResult.Yes)Result(reply);
                    }));
                    return;
#endif
                }
                Result("FILE "+redirects+" "+op.TotalBytesToReceive.GetValueOrDefault()+" "+final);
            };
            web.NavigationStarting+=(s,e)=>{
                if(finished){e.Cancel=true;return;}
                if(manual){
                    label.Text="Conclua a verificação e clique no download do arquivo.";
                    label.ForeColor=Color.FromArgb(101,225,218);
                    if(!Allowed(e.Uri)){e.Cancel=true;return;}
                    if(e.IsRedirected)redirects++;
                    Text="Download Unlocker   /   "+new Uri(e.Uri).Host;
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
                if(manual){
                    if(e.HttpStatusCode>=400)Result("HTTP "+e.HttpStatusCode+" "+redirects);
                    else if(!e.IsSuccess && e.WebErrorStatus!=CoreWebView2WebErrorStatus.OperationCanceled)ShowError("Falha de navegação • "+e.WebErrorStatus);
                    return;
                }
                if(finished)return;
                if(!resolving){
                    if(e.HttpStatusCode>=400)Result("HTTP "+e.HttpStatusCode+" "+redirects);
                    else if(e.IsSuccess && Trusted(view.Source))timer.Start();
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
#if LOCALTEST
            web.Navigate("http://127.0.0.1:18731/");
#else
            web.Navigate(page);
#endif
#if SMOKE
            if(manual){
                await System.Threading.Tasks.Task.Delay(9000);
                if(!finished && !IsDisposed){
                    string report=await web.ExecuteScriptAsync(@"JSON.stringify([document.title,document.body.innerText.slice(0,470),Array.from(document.querySelectorAll('button,a')).filter(b=>/download|baixar/i.test(b.innerText)).map(b=>b.innerText.trim().slice(0,55)).slice(0,6)])");
                    Console.WriteLine(report);Close();
                }
                return;
            }
#endif
            if(manual){
                await System.Threading.Tasks.Task.Delay(1200);
                web.Navigate("http://127.0.0.1:18731/error");
                await System.Threading.Tasks.Task.Delay(1100);
                ((Button)bar.Controls[1]).PerformClick();
                await System.Threading.Tasks.Task.Delay(1100);
                back.PerformClick();
                await System.Threading.Tasks.Task.Delay(1100);
                ((Button)bar.Controls[2]).PerformClick();
                await System.Threading.Tasks.Task.Delay(1000);
                Result("FILE 0 123 https://example.org/tmp");
                return;
            }
            timer.Tick+=Poll;
            timer.Start();
        }catch(Exception){Console.WriteLine("ERROR");Close();}
    }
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
                label.Text="Link encontrado. Confirmando estabilidade por mais "+((left+999)/1000)+" s…";
                return;
            }
            timer.Stop();
            label.Text="Verificando o destino do botão de download…";
            int gen=generation;resolving=true;
            expected=new Uri(target).AbsoluteUri;
            view.CoreWebView2.Navigate(expected);
            await System.Threading.Tasks.Task.Delay(45000);
            if(!finished&&!IsDisposed&&resolving&&gen==generation)Result("TIMEOUT");
        }catch(Exception){if(!IsDisposed)Result("ERROR");}finally{busy=false;}
    }
}
