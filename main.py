import os
import json
import asyncio
import logging
from datetime import datetime, timezone, timedelta
from telegram import Bot, Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
from telegram.constants import ChatType
import config

# Logging setup
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class SandmanBot:
    def __init__(self):
        self.bot_token = config.BOT_TOKEN
        self.owners = set(config.OWNERS)
        self.data_file = "data/bot_data.json"
        self.scheduled_messages = {}
        self.channel_id = None
        self.time_gap = 60  # default 60 seconds
        self.messages_queue = []
        self.current_message_id = None
        self.is_running = False
        
        # Create data directory if not exists
        os.makedirs("data", exist_ok=True)
        self.load_data()
    
    def load_data(self):
        """Bot restart ke baad data load karna"""
        try:
            if os.path.exists(self.data_file):
                with open(self.data_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    self.channel_id = data.get('channel_id')
                    self.time_gap = data.get('time_gap', 60)
                    self.messages_queue = data.get('messages_queue', [])
                    self.owners = set(data.get('owners', config.OWNERS))
                    self.is_running = data.get('is_running', False)
                    logger.info("Data loaded successfully after restart!")
        except Exception as e:
            logger.error(f"Data load error: {e}")
    
    def save_data(self):
        """Data save karna for persistence"""
        try:
            data = {
                'channel_id': self.channel_id,
                'time_gap': self.time_gap,
                'messages_queue': self.messages_queue,
                'owners': list(self.owners),
                'is_running': self.is_running
            }
            with open(self.data_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logger.error(f"Data save error: {e}")
    
    def is_owner(self, user_id):
        """Check if user is owner"""
        return user_id in self.owners
    
    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Start command with Sandman branding"""
        user_id = update.effective_user.id
        chat_type = update.effective_chat.type
        
        if not self.is_owner(user_id):
            await update.message.reply_text("❌ Access denied! Only owners can use Sandman Bot.")
            return
        
        start_text = """
🌙 **SANDMAN BOT** - Channel Auto Poster

👑 **Owner Commands:**
• `/start` - Show this menu
• `/connect <channel_id>` - Connect to channel
• `/setgap <seconds>` - Set time gap between messages
• `/addmessage <text>` - Add message to queue
• `/addmessage_with_button <text>` - Add message with inline button
• `/viewqueue` - View message queue
• `/clearqueue` - Clear all messages
• `/run` - Start posting messages
• `/stop` - Stop posting
• `/addowner <user_id>` - Add new owner
• `/removeowner <user_id>` - Remove owner
• `/status` - Bot status

💡 **Features:**
✅ Auto post messages to channel with delay
✅ Delete previous message before posting new
✅ Add inline buttons to messages
✅ Multiple owners support
✅ Data persistence after restart
✅ Auto delete start message in groups (1 min)

Created by Sandman 🌙
        """
        
        message = await update.message.reply_text(start_text, parse_mode='Markdown')
        
        # Group me auto delete (1 minute)
        if chat_type in [ChatType.GROUP, ChatType.SUPERGROUP]:
            asyncio.create_task(self.auto_delete_message(context.bot, update.effective_chat.id, message.message_id, 60))
    
    async def auto_delete_message(self, bot, chat_id, message_id, delay_seconds):
        """Auto delete message after delay"""
        await asyncio.sleep(delay_seconds)
        try:
            await bot.delete_message(chat_id=chat_id, message_id=message_id)
        except Exception as e:
            logger.error(f"Auto delete error: {e}")
    
    async def connect_channel(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Channel connect karna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not context.args:
            await update.message.reply_text("❌ Usage: `/connect <channel_id>`")
            return
        
        try:
            channel_id = context.args[0]
            if not channel_id.startswith('@') and not channel_id.startswith('-'):
                channel_id = f"@{channel_id}"
            
            self.channel_id = channel_id
            self.save_data()
            await update.message.reply_text(f"✅ Connected to channel: `{channel_id}`", parse_mode='Markdown')
        except Exception as e:
            await update.message.reply_text(f"❌ Error connecting: {str(e)}")
    
    async def set_time_gap(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Time gap set karna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not context.args:
            await update.message.reply_text("❌ Usage: `/setgap <seconds>`")
            return
        
        try:
            gap = int(context.args[0])
            if gap < 10:
                await update.message.reply_text("❌ Minimum gap should be 10 seconds!")
                return
            
            self.time_gap = gap
            self.save_data()
            await update.message.reply_text(f"✅ Time gap set to {gap} seconds")
        except ValueError:
            await update.message.reply_text("❌ Please enter a valid number!")
    
    async def add_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Simple message add karna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not context.args:
            await update.message.reply_text("❌ Usage: `/addmessage <your message>`")
            return
        
        message_text = " ".join(context.args)
        message_data = {
            'text': message_text,
            'type': 'simple',
            'added_by': update.effective_user.first_name,
            'timestamp': datetime.now(timezone.utc).isoformat()
        }
        
        self.messages_queue.append(message_data)
        self.save_data()
        await update.message.reply_text(f"✅ Message added to queue!\nTotal messages: {len(self.messages_queue)}")
    
    async def add_message_with_button(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Message with inline button add karna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not context.args:
            await update.message.reply_text("❌ Usage: `/addmessage_with_button <your message>`")
            return
        
        message_text = " ".join(context.args)
        
        # Button options
        keyboard = [
            [InlineKeyboardButton("📝 Add Custom Button", callback_data=f"add_custom_btn_{len(self.messages_queue)}")],
            [InlineKeyboardButton("👍 Add Like Button", callback_data=f"add_like_btn_{len(self.messages_queue)}")],
            [InlineKeyboardButton("💬 Add Contact Button", callback_data=f"add_contact_btn_{len(self.messages_queue)}")],
            [InlineKeyboardButton("🔗 Add URL Button", callback_data=f"add_url_btn_{len(self.messages_queue)}")],
            [InlineKeyboardButton("❌ Skip Button", callback_data=f"skip_btn_{len(self.messages_queue)}")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        # Temporarily store message
        message_data = {
            'text': message_text,
            'type': 'with_button',
            'button': None,
            'added_by': update.effective_user.first_name,
            'timestamp': datetime.now(timezone.utc).isoformat()
        }
        
        context.user_data[f'temp_message_{len(self.messages_queue)}'] = message_data
        
        await update.message.reply_text(
            f"📝 Message: `{message_text}`\n\nChoose button type:", 
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )
    
    async def button_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Inline button callbacks handle karna"""
        query = update.callback_query
        user_id = query.from_user.id
        
        if not self.is_owner(user_id):
            await query.answer("❌ Access denied!")
            return
        
        data = query.data
        await query.answer()
        
        if data.startswith("add_like_btn_"):
            msg_index = int(data.split("_")[-1])
            temp_msg = context.user_data.get(f'temp_message_{msg_index}')
            if temp_msg:
                temp_msg['button'] = {'text': '👍 Like', 'callback_data': 'liked'}
                self.messages_queue.append(temp_msg)
                self.save_data()
                await query.edit_message_text(f"✅ Message with Like button added!\nTotal messages: {len(self.messages_queue)}")
        
        elif data.startswith("add_contact_btn_"):
            msg_index = int(data.split("_")[-1])
            temp_msg = context.user_data.get(f'temp_message_{msg_index}')
            if temp_msg:
                temp_msg['button'] = {'text': '💬 Contact', 'callback_data': 'contact_us'}
                self.messages_queue.append(temp_msg)
                self.save_data()
                await query.edit_message_text(f"✅ Message with Contact button added!\nTotal messages: {len(self.messages_queue)}")
        
        elif data.startswith("skip_btn_"):
            msg_index = int(data.split("_")[-1])
            temp_msg = context.user_data.get(f'temp_message_{msg_index}')
            if temp_msg:
                temp_msg['type'] = 'simple'
                self.messages_queue.append(temp_msg)
                self.save_data()
                await query.edit_message_text(f"✅ Simple message added!\nTotal messages: {len(self.messages_queue)}")
    
    async def view_queue(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Message queue dekhna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not self.messages_queue:
            await update.message.reply_text("📭 Message queue is empty!")
            return
        
        queue_text = f"📋 **Message Queue** ({len(self.messages_queue)} messages)\n\n"
        
        for i, msg in enumerate(self.messages_queue[:10], 1):  # Show first 10
            msg_preview = msg['text'][:50] + "..." if len(msg['text']) > 50 else msg['text']
            button_info = " 🔘" if msg.get('button') else ""
            queue_text += f"{i}. {msg_preview}{button_info}\n"
        
        if len(self.messages_queue) > 10:
            queue_text += f"\n... and {len(self.messages_queue) - 10} more messages"
        
        await update.message.reply_text(queue_text, parse_mode='Markdown')
    
    async def clear_queue(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Queue clear karna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        self.messages_queue.clear()
        self.save_data()
        await update.message.reply_text("✅ Message queue cleared!")
    
    async def run_bot(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Bot run karna - Sandman mode"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not self.channel_id:
            await update.message.reply_text("❌ Please connect to a channel first using `/connect`")
            return
        
        if not self.messages_queue:
            await update.message.reply_text("❌ No messages in queue! Add messages first.")
            return
        
        if self.is_running:
            await update.message.reply_text("⚠️ Sandman Bot is already running!")
            return
        
        self.is_running = True
        self.save_data()
        
        await update.message.reply_text(f"🌙 **Sandman Bot Started!**\n\n📊 **Details:**\n• Channel: `{self.channel_id}`\n• Messages: {len(self.messages_queue)}\n• Time Gap: {self.time_gap}s\n• Mode: Auto-post with delete previous\n\n✨ *The Sandman is now working...*", parse_mode='Markdown')
        
        # Start posting in background
        asyncio.create_task(self.post_messages_loop(context.bot))
    
    async def stop_bot(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Bot stop karna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        self.is_running = False
        self.save_data()
        await update.message.reply_text("⏹️ Sandman Bot stopped!")
    
    async def post_messages_loop(self, bot):
        """Messages post karne ka main loop"""
        message_index = 0
        
        while self.is_running and self.messages_queue:
            try:
                # Previous message delete karna
                if self.current_message_id:
                    try:
                        await bot.delete_message(chat_id=self.channel_id, message_id=self.current_message_id)
                        logger.info(f"Deleted previous message: {self.current_message_id}")
                    except Exception as e:
                        logger.error(f"Error deleting message: {e}")
                
                # Current message get karna
                current_msg = self.messages_queue[message_index % len(self.messages_queue)]
                
                # Message send karna
                if current_msg['type'] == 'with_button' and current_msg.get('button'):
                    keyboard = [[InlineKeyboardButton(
                        current_msg['button']['text'], 
                        callback_data=current_msg['button']['callback_data']
                    )]]
                    reply_markup = InlineKeyboardMarkup(keyboard)
                    
                    sent_message = await bot.send_message(
                        chat_id=self.channel_id,
                        text=f"{current_msg['text']}\n\n🌙 *Posted by Sandman Bot*",
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
                else:
                    sent_message = await bot.send_message(
                        chat_id=self.channel_id,
                        text=f"{current_msg['text']}\n\n🌙 *Posted by Sandman Bot*",
                        parse_mode='Markdown'
                    )
                
                self.current_message_id = sent_message.message_id
                logger.info(f"Posted message {message_index + 1}: {current_msg['text'][:30]}...")
                
                message_index += 1
                
                # Time gap wait karna
                await asyncio.sleep(self.time_gap)
                
            except Exception as e:
                logger.error(f"Error in posting loop: {e}")
                await asyncio.sleep(10)  # Error ke case me 10 sec wait
    
    async def add_owner(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Naya owner add karna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not context.args:
            await update.message.reply_text("❌ Usage: `/addowner <user_id>`")
            return
        
        try:
            new_owner_id = int(context.args[0])
            self.owners.add(new_owner_id)
            self.save_data()
            await update.message.reply_text(f"✅ New owner added: `{new_owner_id}`\nTotal owners: {len(self.owners)}", parse_mode='Markdown')
        except ValueError:
            await update.message.reply_text("❌ Please enter a valid user ID!")
    
    async def remove_owner(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Owner remove karna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not context.args:
            await update.message.reply_text("❌ Usage: `/removeowner <user_id>`")
            return
        
        try:
            remove_owner_id = int(context.args[0])
            if remove_owner_id in config.OWNERS:  # Original owner ko remove nahi kar sakte
                await update.message.reply_text("❌ Cannot remove original owner!")
                return
            
            if remove_owner_id in self.owners:
                self.owners.remove(remove_owner_id)
                self.save_data()
                await update.message.reply_text(f"✅ Owner removed: `{remove_owner_id}`", parse_mode='Markdown')
            else:
                await update.message.reply_text("❌ User is not an owner!")
        except ValueError:
            await update.message.reply_text("❌ Please enter a valid user ID!")
    
    async def status_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Bot status dekhna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        status = "🟢 Running" if self.is_running else "🔴 Stopped"
        
        status_text = f"""
🌙 **SANDMAN BOT STATUS**

**Status:** {status}
**Connected Channel:** `{self.channel_id or 'Not connected'}`
**Messages in Queue:** {len(self.messages_queue)}
**Time Gap:** {self.time_gap} seconds
**Total Owners:** {len(self.owners)}
**Current Message ID:** {self.current_message_id or 'None'}

**Owners:** {', '.join(map(str, self.owners))}

🕐 Last updated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}
        """
        
        await update.message.reply_text(status_text, parse_mode='Markdown')

def main():
    """Main function"""
    sandman = SandmanBot()
    
    # Application build karna
    application = Application.builder().token(sandman.bot_token).build()
    
    # Handlers add karna
    application.add_handler(CommandHandler("start", sandman.start_command))
    application.add_handler(CommandHandler("connect", sandman.connect_channel))
    application.add_handler(CommandHandler("setgap", sandman.set_time_gap))
    application.add_handler(CommandHandler("addmessage", sandman.add_message))
    application.add_handler(CommandHandler("addmessage_with_button", sandman.add_message_with_button))
    application.add_handler(CommandHandler("viewqueue", sandman.view_queue))
    application.add_handler(CommandHandler("clearqueue", sandman.clear_queue))
    application.add_handler(CommandHandler("run", sandman.run_bot))
    application.add_handler(CommandHandler("stop", sandman.stop_bot))
    application.add_handler(CommandHandler("addowner", sandman.add_owner))
    application.add_handler(CommandHandler("removeowner", sandman.remove_owner))
    application.add_handler(CommandHandler("status", sandman.status_command))
    application.add_handler(CallbackQueryHandler(sandman.button_callback))
    
    print("🌙 Sandman's Bot is starting...")
    print(f"Bot Token: {config.BOT_TOKEN[:10]}...")
    print(f"Owners: {config.OWNERS}")
    
    # Bot run karna
    application.run_polling()

if __name__ == '__main__':
    main()
