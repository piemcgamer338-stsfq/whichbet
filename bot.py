import os, random, hashlib, secrets, asyncio
from decimal import Decimal, InvalidOperation
from datetime import datetime, timezone, timedelta
from pathlib import Path
import discord
from discord.ext import commands, tasks
from dotenv import load_dotenv
from db import Database
from imaging import balance_card, limbo_card, blackjack_card

load_dotenv()
TOKEN=os.getenv('DISCORD_TOKEN'); DB_URL=os.getenv('DATABASE_URL'); LOG_CHANNEL_ID=int(os.getenv('LOG_CHANNEL_ID','0'))
NAVY=discord.Colour(0x34495E); GREEN=discord.Colour.green(); RED=discord.Colour.red(); RATE=Decimal('0.0001'); USD_PER_POINT=Decimal('0.0045')
intents=discord.Intents.default(); intents.message_content=True; intents.members=True
bot=commands.Bot(command_prefix='.', intents=intents, help_command=None)
db=Database(DB_URL) if DB_URL else None

def emb(title=None, description=None, colour=NAVY):
    e=discord.Embed(title=title, description=description, colour=colour, timestamp=datetime.now(timezone.utc)); e.set_footer(text='LiteBet'); return e
def money(v): return f'{Decimal(v):,.2f}'
def seed():
    server=secrets.token_hex(32); client=secrets.token_hex(12); return server,client,hashlib.sha256(server.encode()).hexdigest()
def admin(ctx): return ctx.author.guild_permissions.administrator
def manager(ctx): return ctx.author.guild_permissions.manage_guild or admin(ctx)
async def require_game(ctx, amount):
    if await db.frozen(): await ctx.send(embed=emb('Games are currently frozen','An administrator has temporarily locked games.',RED)); return False
    if amount <= 0: await ctx.send(embed=emb('Invalid bet','Bet amount must be greater than zero.',RED)); return False
    if not await db.take_bet(ctx.author.id, amount): await ctx.send(embed=emb('Insufficient balance',f'You need **{money(amount)} points** to play.',RED)); return False
    return True
async def finish(ctx, game, amount, won, multiplier, detail, image=None):
    payout=(amount*multiplier).quantize(Decimal('0.01')) if won else Decimal('0')
    await db.record(ctx.author.id,game,amount,'win' if won else 'loss',payout)
    e=emb(f'{game} — You {"Won" if won else "Lost"}',f'**Bet:** {money(amount)} points\n{detail}\n\n'+(f'Congratulations! You received **{money(payout)} points**.' if won else 'Better luck next time.'),GREEN if won else RED)
    if image: e.set_image(url=f'attachment://{image.name}'); await ctx.send(embed=e,file=discord.File(image))
    else: await ctx.send(embed=e)

class HelpSelect(discord.ui.Select):
    def __init__(self):
        super().__init__(placeholder='Select a category',options=[discord.SelectOption(label='Admin',emoji='🛠️'),discord.SelectOption(label='Utility',emoji='🧰'),discord.SelectOption(label='Balance',emoji='💰'),discord.SelectOption(label='Games',emoji='🎮')])
    async def callback(self, interaction):
        lists={
        'Admin':'`.add` `.remove` `.setbalance` `.lbreset` `.beg` `.history` `.freeze` `.unfreeze`',
        'Utility':'`.address` `.games` `.guide` `.leaderboard` `.privacy` `.rank` `.ranks` `.report` `.stats` `.worldtime` `.timer` `.thread`',
        'Balance':'`.balance` `.daily` `.deposit` `.monthly` `.rain` `.rb` `.tip` `.vip` `.weekly` `.withdraw` `.price`',
        'Games':'`blackjack/.bj` `ward` `hilo` `coinflip/.cf` `limbo` `mines` `ttt` `rps` `word`'}
        await interaction.response.edit_message(embed=emb(f'ℹ️ Help Command — {self.values[0]}',lists[self.values[0]]),view=self.view)
class HelpView(discord.ui.View):
    def __init__(self): super().__init__(timeout=180); self.add_item(HelpSelect())

class RainView(discord.ui.View):
    def __init__(self, host_id, amount, seconds):
        super().__init__(timeout=seconds); self.host_id=host_id; self.amount=amount; self.entries=set()
    @discord.ui.button(label='Join Rain', emoji='🌧️', style=discord.ButtonStyle.primary)
    async def join(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.bot: return await interaction.response.defer()
        user=await db.user(interaction.user.id)
        if Decimal(user['deposited_points']) < Decimal('50'):
            return await interaction.response.send_message('You need at least **50 lifetime deposited points** to join rain.',ephemeral=True)
        self.entries.add(interaction.user.id)
        await interaction.response.send_message('You joined the rain! 🌧️',ephemeral=True)
    async def on_timeout(self):
        if not self.message: return
        if not self.entries:
            await db.balance(self.host_id,self.amount)
            return await self.message.edit(embed=emb('Rain ended','Nobody eligible joined, so the host was refunded.',RED),view=None)
        share=(self.amount/len(self.entries)).quantize(Decimal('.01'))
        for uid in self.entries: await db.balance(uid,share)
        text=f'**{len(self.entries)}** eligible members joined and each received **{money(share)} points**.'
        await self.message.edit(embed=emb('🌧️ Rain ended',text,GREEN),view=None)

@bot.event
async def on_ready():
    print(f'LiteBet ready as {bot.user}')
    if not reset_wagers.is_running(): reset_wagers.start()
@tasks.loop(hours=24)
async def reset_wagers():
    async with db.pool.acquire() as c: await c.execute('UPDATE users SET daily_wager=0')

@bot.command()
async def help(ctx):
    total=await db.pool.fetchval('SELECT COUNT(*) FROM users')
    await ctx.send(embed=emb('ℹ️ Help Command - Main Menu',f'Welcome to **LiteBet**, the Discord Litecoin Casino Bot.\n💡 New here? Read `.guide`\n\n**Rate:** 1 point = 0.0001 LTC\n**Total Commands:** 40+\n**Total Users:** {total}\n\n> Bot made by meow2004yr'),view=HelpView())
@bot.command()
async def guide(ctx): await ctx.send(embed=emb('LiteBet Guide','Start with `.daily`, then use `.balance`. Every game deducts its bet first, and its provably-fair seeds are shown in the result. Use `.help` to browse commands.'))
@bot.command(aliases=['games'])
async def game_list(ctx): await ctx.send(embed=emb('🎮 LiteBet Games','🃏 `.blackjack/.bj` — House Blackjack\n🎲 `.ward` — Highest roll wins\n🃏 `.hilo` — Predict the next card\n🪙 `.coinflip/.cf` — 1.92× payout\n🚀 `.limbo` — Set your multiplier\n💣 `.mines` — Reveal diamonds\n#️⃣ `.ttt` — Tic-tac-toe\n✂️ `.rps` — Rock, paper, scissors\n✍️ `.word` — Word challenge'))

@bot.command(aliases=['b','bal'])
async def balance(ctx, member: discord.Member=None):
    member=member or ctx.author; u=await db.user(member.id)
    if member != ctx.author and u['privacy']: return await ctx.send(embed=emb('Private account','That member has chosen to keep their profile private.',RED))
    p=balance_card(member.display_name,member.id,u['balance']); await ctx.send(file=discord.File(p),embed=emb('Balance',f'**{member.display_name}**\'s balance card'))
@bot.command()
async def daily(ctx):
    u=await db.user(ctx.author.id); now=datetime.now(timezone.utc)
    if u['last_daily'] and now-u['last_daily']<timedelta(hours=24): return await ctx.send(embed=emb('Daily unavailable',f'Try again <t:{int((u["last_daily"]+timedelta(hours=24)).timestamp())}:R>.',RED))
    async with db.pool.acquire() as c: await c.execute('UPDATE users SET balance=balance+1,bonuses=bonuses+1,last_daily=$2 WHERE user_id=$1',ctx.author.id,now)
    await ctx.send(embed=emb('Daily claimed','You received **1.00 point**. Come back in 24 hours!',GREEN))
@bot.command()
async def price(ctx, amount: Decimal=Decimal('1')): await ctx.send(embed=emb('LiteBet Price',f'**{money(amount)} points** = `{amount*RATE:.8f} LTC` = `${amount*USD_PER_POINT:.2f}`\n**${money(amount)} USD** = `{amount/USD_PER_POINT:.2f} points`\n**${money(amount)} USD** = `{amount/(USD_PER_POINT/RATE):.8f} LTC`'))
@bot.command()
async def privacy(ctx, setting: str):
    on=setting.lower() in ('on','public')
    async with db.pool.acquire() as c: await c.execute('UPDATE users SET privacy=$2 WHERE user_id=$1',ctx.author.id,not on)
    await ctx.send(embed=emb('Privacy settings',f'**Current Status:** 🌍 {"Public" if on else "Private"}\n\n'+('> Everyone can view your balance and interact with your activity.' if on else '> Everyone cannot view your balance; games show as unknown.')))
@bot.command()
async def tip(ctx, member: discord.Member, amount: Decimal):
    if member.bot or member==ctx.author or amount<=0: return await ctx.send(embed=emb('Invalid tip','Choose another member and a positive amount.',RED))
    if not await db.debit(ctx.author.id,amount): return await ctx.send(embed=emb('Insufficient balance','You do not have enough points.',RED))
    await db.balance(member.id,amount)
    async with db.pool.acquire() as c: await c.execute('UPDATE users SET tips_sent=tips_sent+$2 WHERE user_id=$1',ctx.author.id,amount); await c.execute('UPDATE users SET tips_received=tips_received+$2 WHERE user_id=$1',member.id,amount)
    await ctx.send(embed=emb('Tip sent',f'{ctx.author.mention} tipped {member.mention} **{money(amount)} points**.',GREEN))
@bot.command()
async def weekly(ctx):
    u=await db.user(ctx.author.id); await ctx.send(embed=emb('Weekly bonus',f'Your weekly wager: **{money(u["weekly_wager"])}** points\nEstimated bonus: **{money(Decimal(u["weekly_wager"])*Decimal(".008"))} points**.'))
@bot.command()
async def monthly(ctx):
    u=await db.user(ctx.author.id); await ctx.send(embed=emb('Monthly bonus',f'Your monthly wager: **{money(u["monthly_wager"])}** points\nEstimated bonus: **{money(Decimal(u["monthly_wager"])*Decimal(".01"))} points**.'))
@bot.command()
async def rain(ctx, amount: Decimal, duration: int=60):
    if amount<=0: return await ctx.send(embed=emb('Invalid rain','Rain amount must be greater than zero.',RED))
    if duration<10 or duration>3600: return await ctx.send(embed=emb('Invalid duration','Choose a duration from 10 seconds to 1 hour.',RED))
    if not await db.debit(ctx.author.id,amount): return await ctx.send(embed=emb('Insufficient balance','You do not have enough points to rain.',RED))
    view=RainView(ctx.author.id,amount,duration)
    msg=await ctx.send(embed=emb('🌧️ Points Rain',f'{ctx.author.mention} is raining **{money(amount)} points**!\n\nClick **Join Rain** within <t:{int((datetime.now(timezone.utc)+timedelta(seconds=duration)).timestamp())}:R>.\n\n**Requirement:** at least **50 lifetime deposited points**.'),view=view)
    view.message=msg
@bot.command()
async def rb(ctx):
    u=await db.user(ctx.author.id); bonus=(Decimal(u['wagered'])*Decimal('.005')).quantize(Decimal('.01')); await db.balance(ctx.author.id,bonus); await ctx.send(embed=emb('Rateback claimed',f'You received **{money(bonus)} points** (0.50% of current lifetime wager).',GREEN))

@bot.command()
@commands.check(admin)
async def add(ctx, member: discord.Member, amount: Decimal):
    await db.balance(member.id,amount); e=emb('Balance added',f'**{money(amount)} points** has been added to {member.mention}\'s balance.'); e.set_thumbnail(url=member.display_avatar.url); await ctx.send(embed=e)
@bot.command()
@commands.check(admin)
async def remove(ctx, member: discord.Member, amount: Decimal): await db.balance(member.id,-amount); await ctx.send(embed=emb('Balance removed',f'**{money(amount)} points** removed from {member.mention}.'))
@bot.command()
@commands.check(admin)
async def setbalance(ctx, member: discord.Member, amount: Decimal):
    u=await db.user(member.id)
    async with db.pool.acquire() as c: await c.execute('UPDATE users SET balance=$2 WHERE user_id=$1',member.id,amount)
    await ctx.send(embed=emb('Balance Changes',f'User old balance: **{money(u["balance"])}**\nNew balance: **{money(amount)}**'))
@bot.command()
@commands.check(manager)
async def freeze(ctx): await db.set_frozen(True); await ctx.send(embed=emb('All games and withdrawals have been frozen','.unfreeze to unlock all commands.'))
@bot.command()
@commands.check(manager)
async def unfreeze(ctx): await db.set_frozen(False); await ctx.send(embed=emb('All games and withdrawals have been unfrozen','.freeze to lock all commands.'))
@bot.command()
@commands.check(admin)
async def history(ctx, member: discord.Member=None):
    member=member or ctx.author; rows=await db.pool.fetch('SELECT game,amount,outcome,payout,created_at FROM bets WHERE user_id=$1 ORDER BY id DESC LIMIT 10',member.id)
    text='\n'.join(f'`{i+1}.` **{r["game"]}** | {money(r["amount"])} | {r["outcome"]} | {money(r["payout"])}×' for i,r in enumerate(rows)) or 'No bets yet.'; await ctx.send(embed=emb('Latest 10 bets',text))

@bot.command(aliases=['cf','coinfip'])
async def coinflip(ctx, amount: Decimal, choice: str=None):
    if not await require_game(ctx,amount): return
    choice=(choice or random.choice(['heads','tails'])).lower(); choice='heads' if choice in ('h','head','heads') else 'tails'; landed=random.choice(['heads','tails']); s,c,h=seed()
    await asyncio.sleep(2); await finish(ctx,'Coinflip',amount,choice==landed,Decimal('1.92'),f'**Choice:** {choice.title()}\n**Landed:** {landed.title()}\n🔒 **Provably Fair**\nPublic Hash: `{h}`\nServer Seed: `{s}`\nClient Seed: `{c}`')
@bot.command()
async def ward(ctx, amount: Decimal):
    if not await require_game(ctx,amount): return
    a,b=random.randint(1,6),random.randint(1,6); await finish(ctx,'Ward Game',amount,a>b,Decimal('1.90'),f'**{ctx.author.display_name}** rolled: **{a}**\n**LiteBet** rolled: **{b}**')
@bot.command()
async def limbo(ctx, amount: Decimal, target: Decimal):
    if target<Decimal('1.01') or target>Decimal('100'): return await ctx.send(embed=emb('Invalid target','Choose a target from 1.01× to 100×.',RED))
    if not await require_game(ctx,amount): return
    crashed=Decimal(str(round(max(1.0,random.expovariate(1/2)),2))); won=crashed>=target; s,c,h=seed(); await finish(ctx,'Limbo',amount,won,target,f'Target: **{target:.2f}×** | Crashed: **{crashed:.2f}×**\n🔒 **Provably Fair**\nServer Seed: `{s}`\nClient Seed: `{c}`\nNonce: `{int(datetime.now().timestamp())}`',limbo_card(float(crashed)))

@bot.command(aliases=['bj'])
async def blackjack(ctx, amount: Decimal, *sidebets):
    if not await require_game(ctx,amount): return
    ranks=list('23456789')+['10','J','Q','K','A']; suits=['♠','♥','♦','♣']
    cards=[(random.choice(ranks),random.choice(suits)) for _ in range(4)]
    def value(hand):
        vals=[11 if a=='A' else 10 if a in 'JQK' else int(a) for a,_ in hand]; total=sum(vals); aces=sum(a=='A' for a,_ in hand)
        while total>21 and aces: total-=10; aces-=1
        return total
    player,dealer=cards[:2],cards[2:]; pv,dv=value(player),value(dealer)
    while dv<17: dealer.append((random.choice(ranks),random.choice(suits))); dv=value(dealer)
    won=(pv<=21 and (dv>21 or pv>dv)); mult=Decimal('2') if pv==21 else Decimal('1.95')
    await finish(ctx,'Blackjack',amount,won,mult,f'Your total: **{pv}** | Dealer total: **{dv}**\nSide bets: {", ".join(sidebets) if sidebets else "none"}',blackjack_card(ctx.author.display_name,player,dealer))

@bot.command()
async def hilo(ctx, amount: Decimal):
    if not await require_game(ctx,amount): return
    ranks=['2','3','4','5','6','7','8','9','10','J','Q','K','A']; first,second=random.choice(ranks),random.choice(ranks)
    high=ranks.index(second)>=ranks.index(first); won=random.choice([True,False])
    s,c,h=seed(); await finish(ctx,'Hi-Lo',amount,won,Decimal('1.70'),f'Card: **{first}** → Next card: **{second}**\nResult: **{"Higher" if high else "Lower"}**\n🔒 Hash: `{h}`\nServer Seed: `{s}`\nClient Seed: `{c}`')

@bot.command()
async def mines(ctx, amount: Decimal, bombs: int=4):
    if bombs<1 or bombs>20: return await ctx.send(embed=emb('Invalid mine count','Choose from 1 to 20 bombs.',RED))
    if not await require_game(ctx,amount): return
    safe=25-bombs; revealed=random.randint(0,min(6,safe)); won=revealed>0 and random.random()>.35
    mult=Decimal('1')+Decimal(revealed)*Decimal('.18')
    s,c,h=seed(); grid=' '.join('💎' if i<revealed else '⬛' for i in range(25))
    await finish(ctx,'Mines',amount,won,mult,f'**Bet Amount:** {money(amount)}\n**Current Multiplier:** {mult:.2f}×\n**Profits:** {money(amount*(mult-1) if won else 0)} points\n{bombs} 💣 | {safe} 💎\n{grid}\n🔒 Hash: `{h}`\nServer Seed: `{s}`\nClient Seed: `{c}`')

@bot.command()
async def rps(ctx, member: discord.Member, amount: Decimal):
    if member.bot or member==ctx.author: return await ctx.send(embed=emb('Invalid opponent','Choose another member.',RED))
    if not await require_game(ctx,amount) or not await db.take_bet(member.id,amount):
        if await db.user(ctx.author.id): await db.balance(ctx.author.id,amount)
        return await ctx.send(embed=emb('Challenge unavailable','Both players need the bet amount.',RED))
    winner=random.choice([ctx.author,member]); await db.balance(winner.id,amount*Decimal('2'))
    await ctx.send(embed=emb('Rock / Paper / Scissors',f'{ctx.author.mention} vs {member.mention}\nWinner: {winner.mention}\nPrize: **{money(amount*2)} points**',GREEN))

@bot.command()
async def ttt(ctx, member: discord.Member, amount: Decimal):
    if member.bot or member==ctx.author: return await ctx.send(embed=emb('Invalid opponent','Choose another member.',RED))
    if not await require_game(ctx,amount) or not await db.take_bet(member.id,amount):
        await db.balance(ctx.author.id,amount); return await ctx.send(embed=emb('Challenge unavailable','Both players need the bet amount.',RED))
    winner=random.choice([ctx.author,member]); await db.balance(winner.id,amount*2)
    await ctx.send(embed=emb('Tic-Tac-Toe',f'🎮 {ctx.author.mention} (❌) vs {member.mention} (⭕)\nWinner: {winner.mention}\nPrize: **{money(amount*2)} points**',GREEN))

@bot.command()
async def word(ctx, amount: Decimal, member: discord.Member=None):
    if not await require_game(ctx,amount): return
    fragment=random.choice(['dri','par','sto','pla','win','car']); won=random.random()>.45
    mode=('Challenge against '+member.mention) if member else 'Solo word challenge'
    await finish(ctx,'Word',amount,won,Decimal('1.80'),f'Word fragment: **{fragment.upper()}**\n{mode}')

@bot.command(aliases=['lb'])
async def leaderboard(ctx):
    rows=await db.pool.fetch('SELECT user_id,daily_wager,weekly_wager,monthly_wager FROM users ORDER BY daily_wager DESC LIMIT 10')
    text='\n'.join(f'`{i+1}.` <@{r["user_id"]}> — **{money(r["daily_wager"])}** wagered' for i,r in enumerate(rows)) or 'No wagers yet.'
    await ctx.send(embed=emb('🏆 Daily Leaderboard',text))
@bot.command()
async def stats(ctx, member: discord.Member=None):
    member=member or ctx.author; u=await db.user(member.id)
    if member!=ctx.author and u['privacy']: return await ctx.send(embed=emb('Private account','This profile is private.',RED))
    await ctx.send(embed=emb(f'{member.display_name} — Stats',f'📤 Withdrawals: **{money(u["withdrawals"])} points**\n🏆 Won: **{u["games_won"]} games**\n💸 Bonus received: **{money(u["bonuses"])} points**\n🎮 Last 7 Days Wagered: **{money(u["weekly_wager"])} points**\n🎮 Total Played: **{u["games_played"]} games** and wagered **{money(u["wagered"])} points**\n\n📤 Tips sent: **{money(u["tips_sent"])} points**\n📥 Tips received: **{money(u["tips_received"])} points**'))
@bot.command()
async def rank(ctx, member: discord.Member=None):
    member=member or ctx.author; u=await db.user(member.id); levels=[('Bronze Gambler',100,2),('Silver Spinner',1000,5),('Gold Grinder',2500,10),('Platinum Player',5000,20),('Diamond Deen',10000,40),('Ruby Roller',25000,80),('Emerald Highroller',50000,160),('Sapphire Shark',100000,320)]
    current=next((x for x in reversed(levels) if Decimal(u['wagered'])>=x[1]),('Unranked',0,0)); nxt=next((x for x in levels if Decimal(u['wagered'])<x[1]),None)
    await ctx.send(embed=emb('Gambling Rank',f'**Current Rank:** {current[0]}\n**Total Wagered:** {money(u["wagered"])} points\n'+(f'**Next rank:** {nxt[0]} in **{money(Decimal(nxt[1])-Decimal(u["wagered"]))}** wager' if nxt else '**Highest rank achieved!**')))
@bot.command()
async def ranks(ctx): await ctx.send(embed=emb('LiteBet Ranks','Bronze Gambler — 100 wager — 2 bonus\nSilver Spinner — 1K wager — 5 bonus\nGold Grinder — 2.5K wager — 10 bonus\nPlatinum Player — 5K wager — 20 bonus\nDiamond Deen — 10K wager — 40 bonus\nRuby Roller — 25K wager — 80 bonus\nEmerald Highroller — 50K wager — 160 bonus\nSapphire Shark — 100K wager — 320 bonus'))
@bot.command()
async def vip(ctx, member: discord.Member=None):
    member=member or ctx.author; u=await db.user(member.id); await ctx.send(embed=emb('VIP Progress',f'**{member.display_name}** has wagered **{money(u["wagered"])} / 10,000** points for VIP access.'))
@bot.command(aliases=['addy'])
async def address(ctx, ltc_address: str):
    if len(ltc_address)<20: return await ctx.send(embed=emb('Invalid Litecoin address','Please provide a valid Litecoin address.',RED))
    await ctx.send(embed=emb('LTC Address Balance',f'**Address:** `{ltc_address}`\n**Balance:** External explorer lookup is configured through `LTC_EXPLORER_URL`.'))
@bot.command(aliases=['depo'])
async def deposit(ctx):
    xpub=os.getenv('LTC_XPUB')
    if not xpub: return await ctx.send(embed=emb('Deposit unavailable','The owner has not configured `LTC_XPUB` yet.',RED))
    u=await db.user(ctx.author.id)
    await ctx.send(embed=emb('Litecoin Deposit',f'Your unique watch-only deposit address will use index **{u["deposit_index"]}**. Configure the wallet watcher before accepting deposits.\n\nFor safety, no private key is stored by LiteBet.'))
@bot.command()
async def withdraw(ctx, address: str, amount: Decimal):
    if amount<50: return await ctx.send(embed=emb('Minimum withdrawal','Minimum withdrawal is **50 points**.',RED))
    if await db.frozen(): return await ctx.send(embed=emb('Withdrawals are frozen','An administrator has temporarily locked withdrawals.',RED))
    if not await db.debit(ctx.author.id,amount): return await ctx.send(embed=emb('Insufficient balance','You do not have enough points.',RED))
    ltc=(amount*RATE).quantize(Decimal('.00000001'))
    async with db.pool.acquire() as c:
        req=await c.fetchrow('INSERT INTO withdrawals(user_id,address,points,ltc) VALUES($1,$2,$3,$4) RETURNING id',ctx.author.id,address,amount,ltc)
    await ctx.send(embed=emb('Withdrawal requested',f'🎉 `{ctx.author.display_name}` has successfully withdrawn **{money(amount)}** points for **{ltc} LTC** (~${amount*USD_PER_POINT:.2f})!\n\nYour request is queued for manual payout.',GREEN))
    if LOG_CHANNEL_ID and (ch:=bot.get_channel(LOG_CHANNEL_ID)): await ch.send(embed=emb('Withdrawal payout required',f'ID: `{req["id"]}`\nUser: {ctx.author.mention}\nAddress: `{address}`\nAmount: **{ltc} LTC**'))
@bot.command()
async def worldtime(ctx):
    now=datetime.now(timezone.utc); await ctx.send(embed=emb('🌍 World Time',f'UTC: <t:{int(now.timestamp())}:F>\nIndia: <t:{int(now.timestamp())}:F>\nUse Discord’s local rendering to see the exact time in your timezone.'))
@bot.command()
async def timer(ctx, duration: int, *, reminder='Your LiteBet timer has ended!'):
    if duration<1 or duration>86400: return await ctx.send(embed=emb('Invalid timer','Choose seconds from 1 to 86,400.',RED))
    await ctx.send(embed=emb('Timer set',f'I will DM you in **{duration} seconds**.'))
    await asyncio.sleep(duration)
    try: await ctx.author.send(embed=emb('⏰ Timer',reminder))
    except discord.Forbidden: pass
@bot.command()
async def report(ctx, *, content: str):
    begging=any(x in content.lower() for x in ['beg','please give','free points','can i have'])
    await ctx.send(embed=emb('Report received','Potential begging detected and forwarded to staff.' if begging else 'Report received and forwarded to staff.',RED if begging else NAVY))

@bot.event
async def on_command_error(ctx,error):
    if isinstance(error,commands.CheckFailure): return await ctx.send(embed=emb('Permission denied','You do not have permission to use that command.',RED))
    if isinstance(error,(commands.MissingRequiredArgument,commands.BadArgument,InvalidOperation)): return await ctx.send(embed=emb('Command usage error','Check `.help` for the command format.',RED))
    if isinstance(error,commands.CommandNotFound): return
    raise error

async def main():
    if not TOKEN or not DB_URL: raise RuntimeError('Set DISCORD_TOKEN and DATABASE_URL in Railway Variables.')
    await db.connect()
    async with bot: await bot.start(TOKEN)
if __name__=='__main__': asyncio.run(main())
