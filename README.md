<p align="center"><img src="ui/marca.jpg" alt="Lok1zer0" width="100%"></p>

# PlayDownUnlocker

Gerenciador de downloads para Windows, com fila, várias conexões por arquivo e retomada. Feito por **Lok1zer0**.

**[Baixar a versão mais recente](https://github.com/Lok1zer0/PlayDownUnlocker/releases/latest)**

![Tela do PlayDownUnlocker](docs/interface.png)

## O que ele faz

- **Ajusta a velocidade sozinho.** Mede o download e escolhe entre 1 e 64 conexões. Conexões lentas são trocadas no meio do caminho.
- **Resiste a quedas.** Se a internet ou o servidor falhar, ele espera e continua de onde parou, quando o servidor permite.
- **Organiza a fila.** Baixa até 3 arquivos ao mesmo tempo, de sites diferentes, na ordem que você quiser, e mostra a previsão de término.
- **Tem navegador próprio.** Abre a página do arquivo com bloqueador de anúncios (uBlock Origin Lite) e aciona os botões de download.
- **Atualiza sozinho.** Ao abrir, busca a versão nova aqui no GitHub.

O app não resolve captcha: quando aparece um, a janela pisca e você faz a verificação. Ele também respeita os limites e as esperas pedidos pelos sites.

## Como usar

1. Baixe `PlayDownUnlocker.exe` na [página de versões](https://github.com/Lok1zer0/PlayDownUnlocker/releases/latest) e coloque em uma pasta sua. Não precisa instalar.
2. Abra o programa, cole um ou mais links e clique em **Baixar agora**.
3. Se um site pedir verificação, resolva na janela que aparecer.

Requer Windows 10 ou 11 de 64 bits e o [Microsoft Edge WebView2](https://developer.microsoft.com/microsoft-edge/webview2/), que já vem na maioria dos computadores.

**Aviso do Windows na primeira abertura:** o programa ainda não tem assinatura digital, então o SmartScreen pode dizer que ele é desconhecido. Se você baixou desta página, clique em **Mais informações** e depois em **Executar assim mesmo**. Cada versão mostra o SHA-256 do arquivo, para quem quiser conferir.

## Sites compatíveis

| Site | Como funciona |
| --- | --- |
| FileDitch, Mocha, Rootz, Filekeeper, Datanodes | Cole o link. O app aciona os botões e começa |
| 1fichier | Uma conexão por vez e cerca de 1 hora entre downloads, por regra do site |
| VikingFile | Pede uma verificação sua |
| AkiraBox | Só pelo navegador do app: abra um site no menu e clique no link |
| Links diretos HTTP e HTTPS | Cole e baixe |

O ícone de informações ao lado do campo de links explica cada um. Os sites mudam sem aviso; se algum parar de funcionar, abra uma [issue](https://github.com/Lok1zer0/PlayDownUnlocker/issues).

## Atualização automática

Ao abrir, o app consulta a versão mais recente desta página. Se houver uma nova, ele baixa, confere o SHA-256 publicado pelo GitHub, testa se ela abre e só então troca. Nenhum download é interrompido, e a fila e as configurações são mantidas. Fora essa consulta, nada é enviado: não há telemetria.

## Uso responsável

Baixe apenas o que você tem direito de baixar. O projeto não hospeda arquivos e não tem vínculo com os sites citados, com a Sony ou com a marca PlayStation.

## Desenvolver

Use Python 3.12 x64 e PowerShell 7, no Windows.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
pwsh -NoProfile -File .\compilar.ps1 -SoJanela
.\.venv\Scripts\python.exe play.py
```

`testar.ps1` roda a suíte, e `compilar.ps1` gera o EXE e o ZIP em `dist/`. O número da versão fica em `versao.py`.

| Local | Finalidade |
| --- | --- |
| play.py | Janela principal, fila e memória dos sites |
| engine.py e adaptive.py | Transferência, retomada e ajuste de conexões |
| session.py, Shell.cs e Verify.cs | Navegador integrado (WebView2) |
| update.py e versao.py | Atualização automática e número da versão |
| ui/ | Interface |
| testes/ | Testes, com servidores locais |

## Créditos

- [uBlock Origin Lite](https://github.com/uBlockOrigin/uBOL-home), de Raymond Hill, distribuído sem alterações sob a GPLv3 (`verify/UBOL-LICENSE.txt`).
- Microsoft Edge WebView2, sob os termos em `verify/LICENSE.txt` e `verify/NOTICE.txt`.
- Fontes Orbitron e Rajdhani, sob a SIL Open Font License (`ui/OFL-*.txt`).
- Modo HTTP inspirado no [PS5 Download Manager](https://github.com/jpemendonca/PS5-Download-Manager), de jpemendonca, com código próprio.
