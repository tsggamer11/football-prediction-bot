import os
import logging
import requests
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes

# === Load API Keys from Environment ===
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
FOOTBALL_API_KEY = os.getenv("FOOTBALL_API_KEY")

if not TELEGRAM_TOKEN:
    raise EnvironmentError("❌ Missing TELEGRAM_TOKEN in environment variables.")
if not FOOTBALL_API_KEY:
    raise EnvironmentError("❌ Missing FOOTBALL_API_KEY in environment variables.")

# === API Configuration ===
BASE_URL = "https://v3.football.api-sports.io"
HEADERS = {'x-apisports-key': FOOTBALL_API_KEY}

# === Team Name Aliases (Shortcuts) ===
TEAM_ALIASES = {
    # England
    'man city': 'Manchester City', 'manchester city': 'Manchester City',
    'man utd': 'Manchester United', 'man united': 'Manchester United',
    'liverpool': 'Liverpool', 'chelsea': 'Chelsea', 'arsenal': 'Arsenal',
    'spurs': 'Tottenham Hotspur', 'tottenham': 'Tottenham Hotspur',
    'villa': 'Aston Villa', 'west ham': 'West Ham United',
    'leicester': 'Leicester City', 'wolves': 'Wolverhampton Wanderers',
    'southampton': 'Southampton', 'newcastle': 'Newcastle United',
    'brighton': 'Brighton & Hove Albion', 'brentford': 'Brentford',
    'crystal palace': 'Crystal Palace', 'fulham': 'Fulham',

    # Spain
    'barca': 'FC Barcelona', 'barcelona': 'FC Barcelona',
    'real madrid': 'Real Madrid', 'atletico': 'Atletico Madrid',
    'sevilla': 'Sevilla', 'valencia': 'Valencia', 'villarreal': 'Villarreal',

    # Italy
    'juve': 'Juventus', 'juventus': 'Juventus', 'milan': 'AC Milan',
    'ac milan': 'AC Milan', 'inter': 'Inter', 'napoli': 'Napoli',
    'roma': 'AS Roma', 'lazio': 'S.S. Lazio',

    # Germany
    'bayern': 'Bayern Munich', 'dortmund': 'Borussia Dortmund',
    'bvb': 'Borussia Dortmund', 'rb leipzig': 'RB Leipzig',
    'leverkusen': 'Bayer 04 Leverkusen', 'frankfurt': 'Eintracht Frankfurt',

    # France
    'psg': 'Paris Saint-Germain', 'marseille': 'Marseille',
    'lyon': 'Olympique Lyonnais', 'lille': 'LOSC Lille', 'monaco': 'AS Monaco',

    # Common aliases
    'manchester': 'Manchester United', 'real': 'Real Madrid',
    'barca': 'FC Barcelona', 'juventus': 'Juventus',
}

# === Logging Setup ===
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

# === Helper: Search Team by Name (with alias support) ===
def search_team(input_name):
    normalized = input_name.lower().strip()
    official_name = TEAM_ALIASES.get(normalized, input_name)
    url = f"{BASE_URL}/teams"
    params = {'search': official_name}
    try:
        response = requests.get(url, headers=HEADERS, params=params, timeout=10)
        if response.status_code == 200:
            data = response.json()
            if data['results'] > 0:
                team = data['response'][0]['team']
                return team['id'], team['name']
    except Exception as e:
        logging.error(f"Team search failed: {e}")
    return None, None

# === Helper: Get Head-to-Head Matches ===
def get_h2h(team_id_1, team_id_2):
    url = f"{BASE_URL}/fixtures/headtohead"
    params = {'h2h': f'{team_id_1}-{team_id_2}'}
    try:
        response = requests.get(url, headers=HEADERS, params=params, timeout=10)
        if response.status_code == 200:
            return response.json()['response']
    except Exception as e:
        logging.error(f"H2H fetch error: {e}")
    return []

# === Helper: Get Last 5 Games Form ===
def get_form_and_goals(team_id):
    url = f"{BASE_URL}/fixtures"
    params = {'team': team_id, 'last': 5}
    try:
        response = requests.get(url, headers=HEADERS, params=params, timeout=10)
        if response.status_code == 200:
            fixtures = response.json()['response']
            wins = goals_scored = goals_conceded = 0
            for match in fixtures:
                is_home = match['teams']['home']['id'] == team_id
                if is_home:
                    if match['teams']['home']['winner']:
                        wins += 1
                    goals_scored += match['goals']['home']
                    goals_conceded += match['goals']['away']
                else:
                    if match['teams']['away']['winner']:
                        wins += 1
                    goals_scored += match['goals']['away']
                    goals_conceded += match['goals']['home']
            return {
                'wins': wins,
                'avg_scored': round(goals_scored / 5, 1),
                'avg_conceded': round(goals_conceded / 5, 1)
            }
    except Exception as e:
        logging.error(f"Form fetch error: {e}")
    return {'wins': 0, 'avg_scored': 0, 'avg_conceded': 0}

# === Command: /start ===
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "⚽ **Welcome to Football Prediction Bot!**\n\n"
        "I predict:\n"
        "✅ Winner\n"
        "🎯 Both Teams to Score\n"
        "📊 Team Power %\n\n"
        "📌 Use:\n"
        "  `/predict Team1 vs Team2`\n\n"
        "💡 Examples:\n"
        "  `/predict Man Utd vs Liverpool`\n"
        "  `/predict Barca vs Bayern`\n\n"
        "🌍 Works for all leagues & friendlies!",
        parse_mode='Markdown'
    )

# === Command: /predict ===
async def predict(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = ' '.join(context.args)
    if " vs " not in query:
        await update.message.reply_text(
            "❌ Format: `/predict Team1 vs Team2`\n"
            "Try: `/predict Arsenal vs Chelsea`",
            parse_mode='Markdown'
        )
        return

    team1_input, team2_input = [t.strip() for t in query.split(" vs ", 1)]
    await update.message.reply_text("🔍 Fetching match data...")

    # Resolve teams
    team1_id, team1_name = search_team(team1_input)
    team2_id, team2_name = search_team(team2_input)

    if not team1_id:
        await update.message.reply_text(f"❌ Team not found: `{team1_input}`", parse_mode='Markdown')
        return
    if not team2_id:
        await update.message.reply_text(f"❌ Team not found: `{team2_input}`", parse_mode='Markdown')
        return

    # Get H2H
    h2h_matches = get_h2h(team1_id, team2_id)
    h2h_team1_wins = sum(
        1 for m in h2h_matches
        if (m['teams']['home']['id'] == team1_id and m['teams']['home']['winner']) or
           (m['teams']['away']['id'] == team1_id and m['teams']['away']['winner'])
    )
    h2h_team2_wins = len(h2h_matches) - h2h_team1_wins

    # Match info
    if h2h_matches:
        last = h2h_matches[0]
        league_name = last['league']['name']
        country = last['league']['country']
        match_type = last['league']['type'].title()
        type_info = f" ({match_type})"
        warning = " ⚠️" if match_type == "Friendly" else ""
    else:
        league_name = country = "Unknown"
        type_info = warning = ""

    # Form
    form1 = get_form_and_goals(team1_id)
    form2 = get_form_and_goals(team2_id)

    # Power calculation
    score1 = (form1['wins'] * 3) + (form1['avg_scored'] * 2) + (5 - form1['avg_conceded']) + (h2h_team1_wins * 2)
    score2 = (form2['wins'] * 3) + (form2['avg_scored'] * 2) + (5 - form2['avg_conceded']) + (h2h_team2_wins * 2)
    total = score1 + score2
    power1 = max(30, min(70, int((score1 / total) * 100)))
    power2 = 100 - power1

    # Predictions
    winner = team1_name if power1 > power2 + 5 else team2_name if power2 > power1 + 5 else "Draw"
    btts = "Yes" if form1['avg_scored'] >= 1.2 and form2['avg_scored'] >= 1.2 else "No"

    # Send result
    result = (
        f"🏆 *Match*: {team1_name} vs {team2_name}\n\n"
        f"✅ *Winner Prediction*: **{winner}**\n\n"
        f"🎯 *Both Teams to Score*: **{btts}**\n\n"
        f"📊 *Team Power*:\n"
        f"   🔵 {team1_name}: *{power1}%*\n"
        f"   🔴 {team2_name}: *{power2}%*\n\n"
        f"📍 *Last Match*: {league_name} ({country}){type_info}{warning}\n\n"
        f"📈 *Recent Form (Last 5)*:\n"
        f"   {team1_name}: {form1['wins']}W | {form1['avg_scored']} ⚽ | {form1['avg_conceded']} 🛡️\n"
        f"   {team2_name}: {form2['wins']}W | {form2['avg_scored']} ⚽ | {form2['avg_conceded']} 🛡️"
    )
    await update.message.reply_text(result, parse_mode='Markdown')

# === Main App ===
if __name__ == '__main__':
    app = ApplicationBuilder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("predict", predict))

    logging.info("✅ Football Prediction Bot is LIVE!")
    app.run_polling()