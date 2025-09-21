import discord
from discord.ext import commands
from transformers import pipeline
import datetime
import asyncio
import speech_recognition as sr
import pyaudio
import gtts
from io import BytesIO

# IMPORTANT: Replace this with the bot token you copied from the Discord Developer Portal.
DISCORD_TOKEN = "MTQxODkyMDA5NTE3Mzg0MTAwOQ.Ga1z73.0T_eyS2RPaktSBzOui17sTcKwCCYz7X39e4Esc" 

# A dictionary to track the number of violations for each user.
violations = {}

# The 'intents' tell Discord what your bot needs to listen to.
intents = discord.Intents.all()

# Ensure specific privileged intents are explicitly enabled.
intents.message_content = True 
intents.members = True

# Create the bot instance
bot = commands.Bot(command_prefix="!", intents=intents)

# --- AI Model Setup ---
print("Loading AI model...")
classifier = pipeline(
    "text-classification",
    model="unitary/toxic-bert"
)
print("AI model loaded successfully!")

# --- Manual Threat Detection ---
def is_explicit_threat(message_content):
    explicit_threats = [
        "i will kill you", 
        "i will murder you", 
        "i'll kill you",
        "i'll murder you",
        "i am going to kill you",
        "you are going to die",
        "i am gonna kill you"
    ]
    for threat in explicit_threats:
        if threat in message_content.lower():
            return True
    return False

# --- Discord Bot Events ---
@bot.event
async def on_ready():
    """Confirms the bot is online and connected to Discord."""
    print(f'{bot.user} has connected to Discord!')
    print('Bot is ready to monitor messages!')

@bot.event
async def on_message(message):
    """
    Listens for every new message and processes it for harassment.
    """
    if message.author == bot.user:
        return

    message_content = message.content
    
    if message_content.startswith('!start_audio_analysis'):
        await message.channel.send("🎙️ I am listening for a few seconds... Speak now.")
        
        r = sr.Recognizer()
        with sr.Microphone() as source:
            try:
                audio = r.listen(source, timeout=5, phrase_time_limit=5)
                spoken_text = r.recognize_google(audio)
                await message.channel.send(f"I heard: '{spoken_text}'")
                
                await analyze_and_moderate(message, spoken_text)

            except sr.UnknownValueError:
                await message.channel.send("Sorry, I could not understand the audio.")
            except sr.RequestError as e:
                await message.channel.send(f"Could not request results from Google Speech Recognition service; {e}")
            except Exception as e:
                await message.channel.send(f"An error occurred: {e}")
        
        return 

    await analyze_and_moderate(message, message_content)
    await bot.process_commands(message)

# --- Moderation Logic for Both Text and Audio ---
async def analyze_and_moderate(message, text_content):
    """Contains the core moderation and tiered action logic."""
    if is_explicit_threat(text_content):
        print(f"ALERT! Explicit threat detected from {message.author.name} in channel #{message.channel.name}")
        print(f"Message: {text_content}")
        
        user_id = message.author.id
        await message.delete()

        member = message.author
        try:
            await member.kick(reason="Explicit threat detected.")
            await message.channel.send(f"**ALERT!** User {member.display_name} has been kicked for a severe threat. **(Real-time intervention: call terminated)**")
        except discord.Forbidden:
            await message.channel.send(f"**ALERT!** A severe threat was detected, but I was unable to kick {member.display_name} due to missing permissions. **(Real-time intervention: call terminated)**")
        return

    results = classifier(text_content)
    sentiment = results[0]['label']
    score = results[0]['score']

    if sentiment.lower() in ['toxic', 'insult'] and score > 0.9:
        print(f"ALERT! Possible harassment detected from {message.author.name} in channel #{message.channel.name}")
        print(f"Message: {text_content}")
        print(f"Label: {sentiment}, Confidence Score: {score:.2f}")

        user_id = message.author.id

        await message.delete()

        if user_id not in violations:
            violations[user_id] = 1
        else:
            violations[user_id] += 1
        
        member = message.author

        if violations[user_id] == 1 or violations[user_id] == 2:
            await message.channel.send(
                f"**ALERT!** Abusive behavior detected from {member.mention}. "
                f"This is warning #{violations[user_id]} for a **{sentiment}** message."
            )
        
        elif violations[user_id] == 3 or violations[user_id] == 4:
            try:
                timeout_duration = datetime.timedelta(minutes=10)
                await member.edit(timeout=discord.utils.utcnow() + timeout_duration, reason="Repeated abusive behavior.")
                await message.channel.send(f"**ALERT!** {member.display_name} has been temporarily silenced for 10 minutes due to repeated violations.")
            except discord.Forbidden:
                await message.channel.send(f"**ALERT!** I was unable to time out {member.display_name} due to missing permissions.")

        elif violations[user_id] == 5 or violations[user_id] == 6:
            try:
                await member.kick(reason="Repeated violations of community guidelines.")
                await message.channel.send(f"**ALERT!** {member.display_name} has been kicked from the server for repeated abusive behavior.")
            except discord.Forbidden:
                await message.channel.send(f"**ALERT!** I was unable to kick {member.display_name} due to missing permissions.")
        
        elif violations[user_id] > 6:
            try:
                await member.ban(reason="Banned for severe and repeated violations.")
                await message.channel.send(f"**ALERT!** {member.display_name} has been banned for severe and repeated violations.")
            except discord.Forbidden:
                await message.channel.send(f"**ALERT!** I was unable to ban {member.display_name} due to missing permissions.")

    else:
        print(f"No harassment detected: '{text_content}'")

@bot.command()
async def ping(ctx):
    await ctx.send("Pong!")

bot.run(DISCORD_TOKEN)
