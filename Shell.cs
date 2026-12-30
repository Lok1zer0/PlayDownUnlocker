using System;
using System.IO;
using System.Drawing;
using System.Drawing.Text;
using System.Windows.Forms;
using System.Runtime.InteropServices;
// Cores e fonte do aplicativo.
static class Theme {
    public static readonly Color Back=Color.FromArgb(8,9,18),Card=Color.FromArgb(14,15,27),Button=Color.FromArgb(26,26,38),
        Hover=Color.FromArgb(50,35,22),Line=Color.FromArgb(52,53,66),Orange=Color.FromArgb(255,140,0),
        Soft=Color.FromArgb(255,167,51),Text=Color.FromArgb(226,226,236),Grey=Color.FromArgb(170,170,186),Green=Color.FromArgb(25,196,164);
    static readonly PrivateFontCollection fonts=new PrivateFontCollection();
    static bool loaded;
    public static Font Font(float size){
        if(!loaded){
            loaded=true;
            string file=Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"..","ui","Rajdhani-SemiBold.ttf");
            try{if(File.Exists(file))fonts.AddFontFile(file);}catch(Exception){}
        }
        return fonts.Families.Length>0?new Font(fonts.Families[0],size+1.5f):new Font("Segoe UI",size);
    }
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr window,int name,ref int value,int size);
    public static void DarkTitle(IntPtr window){int on=1;try{DwmSetWindowAttribute(window,20,ref on,4);}catch(Exception){}}
}
// Botão plano com texto legível também quando desativado.
class FlatButton : Button {
    bool over;
    protected override void OnMouseEnter(EventArgs e){over=true;base.OnMouseEnter(e);}
    protected override void OnMouseLeave(EventArgs e){over=false;base.OnMouseLeave(e);}
    protected override void OnPaint(PaintEventArgs e){
        var g=e.Graphics;
        g.Clear(Enabled&&over?Theme.Hover:Theme.Button);
        g.TextRenderingHint=TextRenderingHint.AntiAliasGridFit;
        using(var p=new Pen(Enabled&&(over||Focused)?Theme.Orange:Theme.Line))g.DrawRectangle(p,0,0,Width-1,Height-1);
        using(var f=new StringFormat{Alignment=StringAlignment.Center,LineAlignment=StringAlignment.Center})
        using(var b=new SolidBrush(Enabled?ForeColor:Color.FromArgb(110,110,126)))g.DrawString(Text,Font,b,ClientRectangle,f);
    }
}
class Tab : Control {
    public bool On,Alert;
    bool over;
    public Tab(string text){
        Text=text;Dock=DockStyle.Left;Width=150;Cursor=Cursors.Hand;Font=Theme.Font(12);
        SetStyle(ControlStyles.AllPaintingInWmPaint|ControlStyles.OptimizedDoubleBuffer|ControlStyles.UserPaint,true);
        AccessibleRole=AccessibleRole.PageTab;AccessibleName=text;
        MouseEnter+=(s,e)=>{over=true;Invalidate();};MouseLeave+=(s,e)=>{over=false;Invalidate();};
    }
    protected override void OnPaint(PaintEventArgs e){
        var g=e.Graphics;
        g.Clear(On?Theme.Card:Theme.Back);
        g.TextRenderingHint=TextRenderingHint.AntiAliasGridFit;
        g.SmoothingMode=System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
        using(var f=new StringFormat{Alignment=StringAlignment.Center,LineAlignment=StringAlignment.Center})
        using(var b=new SolidBrush(On?Color.White:over||Alert?Theme.Soft:Theme.Grey))g.DrawString(Text,Font,b,ClientRectangle,f);
        using(var b=new SolidBrush(Theme.Orange)){
            if(On)g.FillRectangle(b,0,Height-3,Width,3);
            if(Alert)g.FillEllipse(b,Width-24,Height/2-4,8,8);
        }
    }
}
// Uma janela com duas abas: Sites, para navegar e pegar links, e Download, para a verificação.
// A verificação roda com a janela fora da tela, que só aparece quando o usuário é necessário.
// Entrada:  SITE url | NOTE texto | DOWN id url | HAND id url erro | END id        Saída:  S texto | D id texto
class Shell : Form {
    const string Name0="PlayDownUnlocker by Lok1zer0";
    readonly Tab sitesTab=new Tab("Sites"),downTab=new Tab("Download");
    readonly Panel content=new Panel{Dock=DockStyle.Fill,BackColor=Theme.Back};
    readonly Label idle=new Label{Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleCenter,ForeColor=Theme.Grey,BackColor=Theme.Back,Font=Theme.Font(13),UseCompatibleTextRendering=true};
    Verify sites,download;
    bool onDownload;
    public Shell(){
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Text=Name0;BackColor=Theme.Back;KeyPreview=true;
        var area=Screen.PrimaryScreen.WorkingArea;
        ClientSize=new Size(Math.Min(1200,area.Width-60),Math.Min(840,area.Height-80));
        MinimumSize=new Size(760,520);
        StartPosition=FormStartPosition.Manual;
        Location=new Point(area.Left+(area.Width-Width)/2,area.Top+(area.Height-Height)/2);
#if LOCALTEST
        Location=new Point(-3000,0);ShowInTaskbar=false;
#endif
        var head=new Panel{Dock=DockStyle.Top,Height=44,BackColor=Theme.Back};
        head.Controls.Add(downTab);head.Controls.Add(sitesTab);
        content.Controls.Add(idle);
        Controls.Add(content);Controls.Add(head);
        sitesTab.Click+=(s,e)=>Pick(false);downTab.Click+=(s,e)=>Pick(true);
        KeyDown+=(s,e)=>{
            var v=onDownload?download:sites;
            if(v==null)return;
            if(e.KeyCode==Keys.F5){e.Handled=true;v.Navigate(0);}
            if(e.Alt&&e.KeyCode==Keys.Left){e.Handled=true;v.Navigate(-1);}
        };
        FormClosing+=Leaving;
        Theme.DarkTitle(Handle); // Cria a janela sem mostrar.
        var reader=new System.Threading.Thread(Read){IsBackground=true};
        reader.Start();
    }
    void Read(){
        try{
            string line;
            while((line=Console.ReadLine())!=null){string l=line;BeginInvoke(new Action(()=>Command(l)));}
        }catch(Exception){}
        try{BeginInvoke(new Action(Application.Exit));}catch(Exception){Environment.Exit(0);}
    }
    static void Write(string text){try{Console.WriteLine(text);Console.Out.Flush();}catch(IOException){}}
    public void Out(Verify from,string text){Write(from==sites?"S "+text:"D "+from.Id+" "+text);}
    void Command(string line){
        var p=line.Split(new[]{' '},4);
        if(p[0]=="SITE"&&p.Length==2){
            if(!Verify.Allowed0(p[1]))return;
            if(sites==null){sites=new Verify(this,p[1],true,"");Add(sites);}else sites.Go(p[1]);
            Pick(false);Present();
        }else if(p[0]=="NOTE"){
            if(sites!=null)sites.Note(line.Substring(5));
        }else if(p[0]=="DOWN"&&p.Length==3||p[0]=="HAND"&&p.Length==4){
            Drop();
            Uri u;
            if(!Uri.TryCreate(p[2],UriKind.Absolute,out u)||!Verify.Trusted(u)){Write("D "+p[1]+" ERROR");return;}
            download=new Verify(this,p[2],false,p[1]);Add(download);
            if(sites==null){Pick(true);if(!Visible)Lurk();}else Pick(onDownload);
            if(p[0]=="HAND")download.Manual(p[3]);
        }else if(download!=null&&p.Length>1&&p[1]==download.Id){
            if(p[0]=="END"){Drop();Rest();}
        }
    }
    void Add(Verify v){content.Controls.Add(v);v.CreateControl();}
    void Drop(){if(download==null)return;var d=download;download=null;content.Controls.Remove(d);d.Dispose();}
    // Nada mais a fazer na aba de download.
    void Rest(){if(sites==null)Hide();else Pick(false);}
    public void Finished(Verify v){if(v==download)Rest();}
    // A aba de download precisa do usuário.
    // O usuário está vendo esta aba agora?
    public bool Showing(Verify v){return Visible&&!lurking&&WindowState!=FormWindowState.Minimized&&v==(onDownload?download:sites);}
    public void Attention(Verify v){
        if(v!=download)return;
        Write("D "+v.Id+" CALL");
        Pick(true);Present();
    }
    [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr window,int index);
    [DllImport("user32.dll")] static extern int SetWindowLong(IntPtr window,int index,int value);
    bool lurking;
    Point place;
    protected override bool ShowWithoutActivation{get{return lurking;}}
    // Aberta fora da tela, sem foco e sem botão na barra de tarefas.
    void Lurk(){
        if(!lurking){place=Location;lurking=true;}
        StartPosition=FormStartPosition.Manual;
        Location=new Point(SystemInformation.VirtualScreen.Left-Width-200,0);
        SetWindowLong(Handle,-20,GetWindowLong(Handle,-20)|0x80);
        Show();
    }
    void Present(){
        if(lurking){
            Hide();lurking=false;
            SetWindowLong(Handle,-20,GetWindowLong(Handle,-20)&~0x80);
            Location=place;
        }
        if(!Visible)Show();
        if(WindowState==FormWindowState.Minimized)WindowState=FormWindowState.Normal;
        Activate();
    }
    void Pick(bool toDownload){
        onDownload=toDownload;
        var v=toDownload?download:sites;
        bool waiting=download!=null&&!download.Done;
        sitesTab.On=!toDownload;downTab.On=toDownload;downTab.Alert=waiting&&download.Called&&!toDownload;
        sitesTab.Invalidate();downTab.Invalidate();
        if(v==null||v.Done){
            idle.Text=toDownload?"Nenhum download precisa de você agora.":"Escolha um site no menu do aplicativo para navegar aqui.";
            idle.BringToFront();
        }else{v.BringToFront();v.FocusPage();}
        Titled();
    }
    public void Titled(){
        var v=onDownload?download:sites;
        Text=v==null||v.Done||v.Place==""?Name0:Name0+"   /   "+v.Place;
    }
    void CloseSites(){if(sites==null)return;Out(sites,"CLOSED");var s=sites;sites=null;content.Controls.Remove(s);s.Dispose();}
    void Cancel(){if(download==null||download.Done)return;Out(download,"");Drop();}
    void Leaving(object sender,FormClosingEventArgs e){
        if(e.CloseReason!=CloseReason.UserClosing)return;
        e.Cancel=true;
        // Com as duas abas em uso, o X fecha só a que está à frente.
        if(sites!=null&&download!=null&&!download.Done){
            if(onDownload){Cancel();Pick(false);}else{CloseSites();Pick(true);}
            return;
        }
        Cancel();CloseSites();Hide();
    }
}
