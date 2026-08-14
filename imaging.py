from PIL import Image, ImageDraw, ImageFont, ImageFilter
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).parent
OUT = ROOT / 'assets' / 'generated'; OUT.mkdir(parents=True, exist_ok=True)
def font(size, bold=False):
    return ImageFont.truetype('C:/Windows/Fonts/arialbd.ttf' if bold else 'C:/Windows/Fonts/arial.ttf', size)
def balance_card(name, uid, points):
    im=Image.new('RGB',(800,500),'#101c2d'); d=ImageDraw.Draw(im)
    for x,y in [(110,60),(330,100),(650,72),(720,290),(220,405)]: d.text((x,y),'✦',font=font(16),fill='#244466')
    d.ellipse((57,47,193,183),fill='#4285ff'); d.ellipse((61,51,189,179),fill='#1a2d47')
    d.text((229,84),name[:20],font=font(45,True),fill='#e6eefb'); d.text((229,145),f'ID: {uid}',font=font(21),fill='#8ea4c3')
    title='POINTS BALANCE'; bbox=d.textbbox((0,0),title,font=font(25,True)); d.text(((800-(bbox[2]))/2,225),title,font=font(25,True),fill='#8497b2')
    value=f'{points:,.2f}'; bbox=d.textbbox((0,0),value,font=font(92,True)); d.text(((800-bbox[2])/2,262),value,font=font(92,True),fill='#4285ff')
    ltc=f'{float(points)*.0001:.4f} LTC'; bbox=d.textbbox((0,0),ltc,font=font(25)); d.text(((800-bbox[2])/2,370),ltc,font=font(25),fill='#c0cee2')
    d.text((59,456),'LiteBet Casino',font=font(21,True),fill='#8497b2'); stamp=datetime.now().strftime('%b %d, %Y, %I:%M %p'); d.text((510,456),stamp,font=font(17,True),fill='#8497b2')
    p=OUT/f'balance_{uid}.png'; im.save(p); return p
def limbo_card(crashed):
    im=Image.new('RGB',(700,300),'#111827'); d=ImageDraw.Draw(im); d.ellipse((90,130,610,650),fill='#18253a')
    t='CRASHED AT'; b=d.textbbox((0,0),t,font=font(22,True)); d.text(((700-b[2])/2,14),t,font=font(22,True),fill='#93a4be')
    t=f'{crashed:.2f}x'; b=d.textbbox((0,0),t,font=font(58,True)); d.text(((700-b[2])/2,43),t,font=font(58,True),fill='#ff5d6c')
    p=OUT/'limbo.png'; im.save(p); return p
def blackjack_card(username, player, dealer):
    im=Image.new('RGB',(1200,1284),'#003b08'); d=ImageDraw.Draw(im)
    d.text((60,65),datetime.now().strftime('%b %d, %Y, %I:%M %p'),font=font(33),fill='#eef3ee'); b=d.textbbox((0,0),username,font=font(33));d.text((1125-b[2],65),username,font=font(33),fill='#eef3ee')
    def total(cards): return sum(11 if r=='A' else 10 if r in 'JQK' else int(r) for r,_ in cards)
    def section(cards,y,label):
        text=f'{label}: {total(cards)}'; b=d.textbbox((0,0),text,font=font(44,True));d.text(((1200-b[2])/2,y),text,font=font(44,True),fill='#f3f6f3')
        cardw=255; start=(1200-(len(cards)*cardw+(len(cards)-1)*42))//2
        suit_file={'♠':'spades','♥':'hearts','♦':'diamonds','♣':'clubs'}
        for i,(rank,suit) in enumerate(cards):
            x=start+i*(cardw+42); asset=ROOT/'assets'/'cards'/f'{rank}_of_{suit_file[suit]}.png'
            if asset.exists(): im.paste(Image.open(asset).convert('RGB').resize((cardw,385)),(x,y+78))
            else: d.rounded_rectangle((x,y+78,x+cardw,y+463),radius=18,fill='#f8fafc'); d.text((x+25,y+100),rank+suit,font=font(54,True),fill='#c72c41' if suit in '♥♦' else '#152033')
    section(player,145,'Your cards'); d.text((185,677),'LiteBet Blackjack',font=font(70,True),fill='#003208'); section(dealer,735,'Dealer cards')
    p=OUT/'blackjack.png'; im.save(p); return p
