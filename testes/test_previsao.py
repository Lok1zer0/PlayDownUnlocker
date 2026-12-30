"""Previsao de termino: estavel, honesta quando nao ha dados, e visivel na fila."""
from play import Forecast
MB=10**6
def feed(rates,step=.5,start=0):
 f=Forecast();amount=start;out=[]
 for i,r in enumerate(rates):
  out.append(f.add(100+i*step,amount,1000*MB-amount));amount+=r*step
 return out,1000*MB-amount
# Velocidade constante: comeca a prever em poucos segundos e acerta.
out,left=feed([10*MB]*60)
assert out[0] is None and out[3] is None and out[12] is not None
assert abs(out[-1]-left/(10*MB))<2,out[-1]
# Rajadas nao fazem o numero pular.
out,_=feed([20*MB if i%4<2 else 1*MB for i in range(120)])
ends=[e+i*.5 for i,e in enumerate(out) if i>=60];assert max(ends)-min(ends)<.15*max(ends),(min(ends),max(ends))
# Mudanca real de velocidade e acompanhada.
out,left=feed([20*MB]*60+[5*MB]*80)
assert abs(out[-1]-left/(5*MB))<.1*left/(5*MB),out[-1]
# Parado: nenhuma promessa.
out,_=feed([10*MB]*40+[0]*60);assert out[-1] is None
# Retomada e reinicio: o que ja existia nao conta como velocidade.
f=Forecast();[f.add(i,900*MB+i*MB,100*MB) for i in range(10)];assert f.add(10,5*MB,995*MB) is None
# Tamanho desconhecido.
assert Forecast().add(1,5,0) is None
print('Previsao PASS')
