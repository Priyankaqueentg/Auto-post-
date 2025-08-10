import os
import json
import asyncio
import logging
from datetime import datetime, timezone, timedelta
from telegram import Bot, Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes
from telegram.constants import ChatType
import config
from database import MongoDB

# Logging setup
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class SandmanBot:
    def __init__(self):
        self.bot_token = config.BOT_TOKEN
        self.owners = set(config.OWNERS)
        self.db = MongoDB()  # MongoDB instance
        self.channel_id = None
        self.time_gap = 60  # default 60 seconds
        self.messages_queue = []
        self.current_message_id = None
        self.is_running = False
        
        # Load data from MongoDB
        self.load_data()
    
    def load_data(self):
        """MongoDB se data load karna"""
        try:
            data = self.db.load_bot_data()
            if data:
                self.channel_id = data.get('channel_id')
                self.time_gap = data.get('time_gap', 60)
                self.messages_queue = data.get('messages_queue', [])
                self.owners = set(data.get('owners', config.OWNERS))
                self.is_running = data.get('is_running', False)
                logger.info("✅ Data loaded from MongoDB successfully!")
            else:
                logger.info("📭 No previous data found, using defaults")
        except Exception as e:
            logger.error(f"❌ Data load error: {e}")
    
    def save_data(self):
        """MongoDB me data save karna"""
        try:
            data = {
                'channel_id': self.channel_id,
                'time_gap': self.time_gap,
                'messages_queue': self.messages_queue,
                'owners': list(self.owners),
                'is_running': self.is_running,
                'last_updated': datetime.now(timezone.utc).isoformat()
            }
            success = self.db.save_bot_data(data)
            if success:
                logger.info("✅ Data saved to MongoDB successfully!")
        except Exception as e:
            logger.error(f"❌ Data save error: {e}")
    
    def is_owner(self, user_id):
        """Check if user is owner"""
        return user_id in self.owners
    
    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Start command with inline buttons and shorter message"""
        user_id = update.effective_user.id
        chat_type = update.effective_chat.type
        
        if not self.is_owner(user_id):
            await update.message.reply_text("❌ Access denied! Only authorized users can use this bot.")
            return
        
        start_text = """
🤖 **SANDMAN'S AUTO CHANNEL POSTER**
*MongoDB Database Powered*

🚀 **Quick Setup:**
1. `/connect @channel` - Connect channel/group
2. `/addmessage Hello!` - Add messages  
3. `/run` - Start auto posting

⚙️ **Key Commands:**
• `/setgap 300` - Set time gap (5 min)
• `/viewqueue` - View messages
• `/status` - Bot status
• `/dbstats` - Database info

✨ **Features:** Auto post, delete previous, inline buttons, MongoDB storage, admin management

💻 **Run:** `sandy python main.py`
        """
        
        # Inline keyboard with 2 buttons
        keyboard = [
            [
                InlineKeyboardButton("📋 View Commands", callback_data="show_commands"),
                InlineKeyboardButton("📊 Bot Status", callback_data="show_status")
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        message = await update.message.reply_text(
            start_text, 
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )
        
        # Group me auto delete (1 minute)
        if chat_type in [ChatType.GROUP, ChatType.SUPERGROUP]:
            asyncio.create_task(self.auto_delete_message(context.bot, update.effective_chat.id, message.message_id, 60))
    
    async def start_button_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle start message inline buttons with back navigation"""
        query = update.callback_query
        user_id = query.from_user.id
        
        if not self.is_owner(user_id):
            await query.answer("❌ Access denied!")
            return
        
        data = query.data
        await query.answer()
        
        if data == "show_commands":
            commands_text = """
📋 **ALL COMMANDS**

**Setup Commands:**
• `/connect <id>` - Connect channel/group
• `/test` - Test connection
• `/setgap <sec>` - Time gap between posts

**Message Commands:**  
• `/addmessage <text>` - Add simple message
• `/addmessage_with_button <text>` - Message with button
• `/viewqueue` - View all messages
• `/clearqueue` - Clear all messages

**Control Commands:**
• `/run` - Start auto posting  
• `/stop` - Stop posting
• `/status` - Bot status
• `/dbstats` - Database statistics

**Admin Commands:**
• `/addadmins <user_id>` - Add admin
• `/removeowner <user_id>` - Remove admin

🌙 **Created by Sandman**
            """
            
            # Enhanced keyboard with multiple options
            back_keyboard = [
                [
                    InlineKeyboardButton("📊 Quick Status", callback_data="show_status"),
                    InlineKeyboardButton("💾 DB Stats", callback_data="show_db_stats")
                ],
                [
                    InlineKeyboardButton("🔙 Back to Menu", callback_data="back_to_menu")
                ]
            ]
            back_reply_markup = InlineKeyboardMarkup(back_keyboard)
            
            await query.edit_message_text(
                commands_text, 
                reply_markup=back_reply_markup,
                parse_mode='Markdown'
            )
        
        elif data == "show_status":
            # Get current status
            status = "🟢 Running" if self.is_running else "🔴 Stopped"
            connection_status = "✅ Connected" if self.channel_id else "❌ Not connected"
            db_status = "✅ MongoDB" if self.db.connected else "⚠️ JSON Fallback"
            
            status_text = f"""
📊 **QUICK STATUS**

**🤖 Bot:** {status}
**🔗 Channel:** {connection_status}
**💾 Database:** {db_status}
**💬 Messages:** {len(self.messages_queue)}
**👥 Admins:** {len(self.owners)}

**🎯 Target:** `{self.channel_id or 'Not set'}`
**⏱️ Gap:** {self.time_gap}s

🌙 **Sandman Bot Ready!**
            """
            
            # Enhanced navigation
            back_keyboard = [
                [
                    InlineKeyboardButton("📋 View Commands", callback_data="show_commands"),
                    InlineKeyboardButton("💾 DB Stats", callback_data="show_db_stats")
                ],
                [
                    InlineKeyboardButton("🔙 Back to Menu", callback_data="back_to_menu")
                ]
            ]
            back_reply_markup = InlineKeyboardMarkup(back_keyboard)
            
            await query.edit_message_text(
                status_text, 
                reply_markup=back_reply_markup,
                parse_mode='Markdown'
            )
        
        elif data == "show_db_stats":
            # Get database stats
            stats = self.db.get_stats()
            
            if stats.get('connected'):
                stats_text = f"""
💾 **DATABASE STATISTICS**

**🔗 Status:** ✅ MongoDB Connected
**🗄️ Database:** `{stats.get('database', 'N/A')}`
**📋 Collection:** `{stats.get('collection', 'N/A')}`
**📝 Messages:** {stats.get('total_messages', 0)}
**⚙️ Config:** {'✅ Exists' if stats.get('config_exists') else '❌ Missing'}

**🌐 Features:**
• Real-time sync
• Auto backup
• Professional storage

🕐 **Updated:** {datetime.now(timezone.utc).strftime('%H:%M:%S UTC')}
                """
            else:
                stats_text = f"""
💾 **DATABASE STATISTICS**

**🔗 Status:** ❌ MongoDB Offline
**📁 Fallback:** JSON File
**⚠️ Note:** Using local storage

**💡 MongoDB Setup:**
1. Check connection string
2. Verify MongoDB service
3. Restart bot

🕐 **Checked:** {datetime.now(timezone.utc).strftime('%H:%M:%S UTC')}
                """
            
            # Navigation buttons
            back_keyboard = [
                [
                    InlineKeyboardButton("📋 Commands", callback_data="show_commands"),
                    InlineKeyboardButton("📊 Status", callback_data="show_status")
                ],
                [
                    InlineKeyboardButton("🔙 Back to Menu", callback_data="back_to_menu")
                ]
            ]
            back_reply_markup = InlineKeyboardMarkup(back_keyboard)
            
            await query.edit_message_text(
                stats_text, 
                reply_markup=back_reply_markup,
                parse_mode='Markdown'
            )
        
        elif data == "back_to_menu":
            # Original start message
            start_text = """
🤖 **SANDMAN'S AUTO CHANNEL POSTER**
*MongoDB Database Powered*

🚀 **Quick Setup:**
1. `/connect @channel` - Connect channel/group
2. `/addmessage Hello!` - Add messages  
3. `/run` - Start auto posting

⚙️ **Key Commands:**
• `/setgap 300` - Set time gap (5 min)
• `/viewqueue` - View messages
• `/status` - Bot status
• `/dbstats` - Database info

✨ **Features:** Auto post, delete previous, inline buttons, MongoDB storage, admin management

💻 **Run:** `sandy python main.py`
            """
            
            # Original inline keyboard with 2 buttons
            keyboard = [
                [
                    InlineKeyboardButton("📋 View Commands", callback_data="show_commands"),
                    InlineKeyboardButton("📊 Bot Status", callback_data="show_status")
                ]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await query.edit_message_text(
                start_text, 
                reply_markup=reply_markup,
                parse_mode='Markdown'
            )
    
    async def auto_delete_message(self, bot, chat_id, message_id, delay_seconds):
        """Auto delete message after delay"""
        await asyncio.sleep(delay_seconds)
        try:
            await bot.delete_message(chat_id=chat_id, message_id=message_id)
        except Exception as e:
            logger.error(f"Auto delete error: {e}")
    
    async def connect_channel(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Channel/Group connect karna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not context.args:
            await update.message.reply_text("""
❌ **Usage:**
**Public Channel/Group:** `/connect @channelname`
**Private Channel/Group:** `/connect -100123456789`

💡 **Steps:**
1. Add bot to your channel/group
2. Make bot **admin** with send/delete permissions
3. Use appropriate format for connection

🔍 **How to get Private Group ID:**
• Add bot to private group
• Send any message in group
• Use format: -100XXXXXXXXX

💻 **Run Command:** `sandy python main.py`
            """, parse_mode='Markdown')
            return
        
        try:
            chat_id = context.args[0]
            
            # Test connection
            try:
                chat_info = await context.bot.get_chat(chat_id)
                bot_member = await context.bot.get_chat_member(chat_id, context.bot.id)
                
                # Check admin status
                if bot_member.status not in ['administrator', 'creator']:
                    await update.message.reply_text("⚠️ Bot is not admin! Please make bot admin first with send/delete permissions.")
                    return
                
                self.channel_id = chat_id
                self.save_data()  # MongoDB me save
                
                # Determine type
                if chat_info.type == 'channel':
                    chat_type = "Private Channel" if chat_id.startswith('-100') else "Public Channel"
                elif chat_info.type in ['group', 'supergroup']:
                    chat_type = "Private Group" if chat_id.startswith('-100') else "Public Group"
                else:
                    chat_type = "Unknown"
                
                await update.message.reply_text(
                    f"✅ **Connected successfully!**\n"
                    f"📋 **Name:** {chat_info.title}\n"
                    f"🔗 **Type:** {chat_type}\n" 
                    f"📊 **ID:** `{chat_id}`\n"
                    f"🤖 **Bot Status:** Admin with required permissions\n"
                    f"💾 **Database:** MongoDB Connected\n"
                    f"🚀 **Ready to post messages!**",
                    parse_mode='Markdown'
                )
                
            except Exception as e:
                error_msg = str(e).lower()
                if "chat not found" in error_msg:
                    await update.message.reply_text(
                        "❌ **Connection Failed!**\n\n"
                        "**Common Issues:**\n"
                        "• Bot not added to channel/group\n"
                        "• Bot not made admin\n"
                        "• Wrong ID format\n"
                        "• Private group requires -100 prefix\n\n"
                        "**Solutions:**\n"
                        "1. Add bot to your channel/group\n"
                        "2. Make bot admin with send & delete permissions\n"
                        "3. Use correct format: `@name` or `-100XXXXX`",
                        parse_mode='Markdown'
                    )
                else:
                    await update.message.reply_text(f"❌ Connection error: {str(e)}")
                    
        except Exception as e:
            await update.message.reply_text(f"❌ Error: {str(e)}")
    
    async def test_connection(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Channel/Group connection test karna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
            
        if not self.channel_id:
            await update.message.reply_text("❌ No channel/group connected! Use `/connect` first.")
            return
        
        try:
            chat_info = await context.bot.get_chat(self.channel_id)
            bot_member = await context.bot.get_chat_member(self.channel_id, context.bot.id)
            
            await update.message.reply_text(f"""
✅ **Connection Test Successful!**

📋 **Channel/Group Info:**
• **Title:** {chat_info.title}
• **Type:** {chat_info.type.title()}
• **ID:** `{self.channel_id}`
• **Members:** {chat_info.member_count if hasattr(chat_info, 'member_count') else 'N/A'}

🤖 **Bot Status:**
• **Role:** {bot_member.status.title()}
• **Can Send:** {'✅' if bot_member.can_send_messages else '❌'}
• **Can Delete:** {'✅' if bot_member.can_delete_messages else '❌'}

💾 **Database Status:** {'✅ MongoDB Connected' if self.db.connected else '⚠️ JSON Fallback'}

🔧 **Ready Status:** Ready to post messages!
            """, parse_mode='Markdown')
        except Exception as e:
            await update.message.reply_text(f"❌ Connection test failed: {str(e)}")
    
    async def set_time_gap(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Time gap set karna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not context.args:
            await update.message.reply_text("""
❌ **Usage:** `/setgap <seconds>`

**Examples:**
• `/setgap 60` - 1 minute gap
• `/setgap 300` - 5 minutes gap
• `/setgap 3600` - 1 hour gap

**Minimum:** 10 seconds
            """, parse_mode='Markdown')
            return
        
        try:
            gap = int(context.args[0])
            if gap < 10:
                await update.message.reply_text("❌ Minimum gap should be 10 seconds!")
                return
            
            self.time_gap = gap
            self.save_data()  # MongoDB me save
            
            # Format time display
            hours = gap // 3600
            minutes = (gap % 3600) // 60
            seconds = gap % 60
            
            time_parts = []
            if hours > 0:
                time_parts.append(f"{hours}h")
            if minutes > 0:
                time_parts.append(f"{minutes}m")
            if seconds > 0:
                time_parts.append(f"{seconds}s")
            
            time_text = " ".join(time_parts)
            
            await update.message.reply_text(f"✅ Time gap set to **{gap} seconds** ({time_text})\n💾 Saved to MongoDB", parse_mode='Markdown')
        except ValueError:
            await update.message.reply_text("❌ Please enter a valid number!")
    
    async def add_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Simple message add karna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not context.args:
            await update.message.reply_text("""
❌ **Usage:** `/addmessage <your message>`

**Example:**
`/addmessage Hello World! This is my message.`

**Note:** Message can contain emojis and formatting.
            """, parse_mode='Markdown')
            return
        
        message_text = " ".join(context.args)
        
        if len(message_text) > 4000:
            await update.message.reply_text("❌ Message too long! Maximum 4000 characters allowed.")
            return
        
        message_data = {
            'text': message_text,
            'type': 'simple',
            'added_by': update.effective_user.first_name,
            'timestamp': datetime.now(timezone.utc).isoformat()
        }
        
        self.messages_queue.append(message_data)
        self.save_data()  # MongoDB me save
        
        await update.message.reply_text(
            f"✅ **Message added to queue!**\n"
            f"📊 **Total messages:** {len(self.messages_queue)}\n"
            f"📝 **Preview:** `{message_text[:100]}{'...' if len(message_text) > 100 else ''}`\n"
            f"💾 **Saved to:** MongoDB Database",
            parse_mode='Markdown'
        )
    
    async def add_message_with_button(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Message with inline button add karna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not context.args:
            await update.message.reply_text("""
❌ **Usage:** `/addmessage_with_button <your message>`

**Example:**
`/addmessage_with_button Check out our new product!`

Then choose button type and customize text & URL.
            """, parse_mode='Markdown')
            return
        
        message_text = " ".join(context.args)
        
        if len(message_text) > 4000:
            await update.message.reply_text("❌ Message too long! Maximum 4000 characters allowed.")
            return
        
        # Button options with edit capabilities
        keyboard = [
            [InlineKeyboardButton("📝 Custom Button", callback_data=f"add_custom_btn_{len(self.messages_queue)}")],
            [InlineKeyboardButton("👍 Like Button", callback_data=f"add_like_btn_{len(self.messages_queue)}")],
            [InlineKeyboardButton("💬 Contact Button", callback_data=f"add_contact_btn_{len(self.messages_queue)}")],
            [InlineKeyboardButton("🔗 URL Button (Editable)", callback_data=f"add_url_btn_{len(self.messages_queue)}")],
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
            f"📝 **Message:** `{message_text}`\n\n🔘 **Choose button type:**\n💡 *URL button allows custom text & URL editing*", 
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
                self.save_data()  # MongoDB me save
                await query.edit_message_text(f"✅ Message with **Like button** added!\n📊 **Total messages:** {len(self.messages_queue)}\n💾 **Saved to:** MongoDB", parse_mode='Markdown')
        
        elif data.startswith("add_contact_btn_"):
            msg_index = int(data.split("_")[-1])
            temp_msg = context.user_data.get(f'temp_message_{msg_index}')
            if temp_msg:
                temp_msg['button'] = {'text': '💬 Contact', 'callback_data': 'contact_us'}
                self.messages_queue.append(temp_msg)
                self.save_data()  # MongoDB me save
                await query.edit_message_text(f"✅ Message with **Contact button** added!\n📊 **Total messages:** {len(self.messages_queue)}\n💾 **Saved to:** MongoDB", parse_mode='Markdown')
        
        elif data.startswith("add_url_btn_"):
            msg_index = int(data.split("_")[-1])
            context.user_data[f'editing_url_btn_{msg_index}'] = True
            await query.edit_message_text(
                f"🔗 **URL Button Setup**\n\n"
                f"Please send button text and URL in this format:\n"
                f"`Button Text | https://example.com`\n\n"
                f"**Example:**\n"
                f"`Visit Website | https://google.com`\n"
                f"`Join Channel | https://t.me/yourchannel`\n\n"
                f"💡 *Send your button text and URL now:*",
                parse_mode='Markdown'
            )
        
        elif data.startswith("add_custom_btn_"):
            msg_index = int(data.split("_")[-1])
            context.user_data[f'editing_custom_btn_{msg_index}'] = True
            await query.edit_message_text(
                f"📝 **Custom Button Setup**\n\n"
                f"Please send your custom button text:\n\n"
                f"**Example:**\n"
                f"`Subscribe Now`\n"
                f"`Get More Info`\n\n"
                f"💡 *Send your button text now:*",
                parse_mode='Markdown'
            )
        
        elif data.startswith("skip_btn_"):
            msg_index = int(data.split("_")[-1])
            temp_msg = context.user_data.get(f'temp_message_{msg_index}')
            if temp_msg:
                temp_msg['type'] = 'simple'
                self.messages_queue.append(temp_msg)
                self.save_data()  # MongoDB me save
                await query.edit_message_text(f"✅ **Simple message** added!\n📊 **Total messages:** {len(self.messages_queue)}\n💾 **Saved to:** MongoDB", parse_mode='Markdown')
    
    async def handle_button_input(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle button text/URL input"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        message_text = update.message.text
        
        # Check for URL button editing
        for key in context.user_data:
            if key.startswith('editing_url_btn_'):
                msg_index = int(key.split('_')[-1])
                if '|' in message_text:
                    button_text, url = message_text.split('|', 1)
                    button_text = button_text.strip()
                    url = url.strip()
                    
                    if url.startswith(('http://', 'https://', 't.me/')):
                        temp_msg = context.user_data.get(f'temp_message_{msg_index}')
                        if temp_msg:
                            temp_msg['button'] = {'text': button_text, 'url': url}
                            self.messages_queue.append(temp_msg)
                            self.save_data()  # MongoDB me save
                            await update.message.reply_text(
                                f"✅ **URL button added successfully!**\n\n"
                                f"🔘 **Button Text:** `{button_text}`\n"
                                f"🔗 **URL:** `{url}`\n"
                                f"📊 **Total messages:** {len(self.messages_queue)}\n"
                                f"💾 **Saved to:** MongoDB Database",
                                parse_mode='Markdown'
                            )
                            del context.user_data[key]
                            return
                    else:
                        await update.message.reply_text("❌ Invalid URL! Please use format: `Button Text | https://example.com`")
                        return
                else:
                    await update.message.reply_text("❌ Invalid format! Please use: `Button Text | https://example.com`")
                    return
            
            # Check for custom button editing
            elif key.startswith('editing_custom_btn_'):
                msg_index = int(key.split('_')[-1])
                button_text = message_text.strip()
                
                temp_msg = context.user_data.get(f'temp_message_{msg_index}')
                if temp_msg:
                    temp_msg['button'] = {'text': button_text, 'callback_data': 'custom_action'}
                    self.messages_queue.append(temp_msg)
                    self.save_data()  # MongoDB me save
                    await update.message.reply_text(
                        f"✅ **Custom button added successfully!**\n\n"
                        f"🔘 **Button Text:** `{button_text}`\n"
                        f"📊 **Total messages:** {len(self.messages_queue)}\n"
                        f"💾 **Saved to:** MongoDB Database",
                        parse_mode='Markdown'
                    )
                    del context.user_data[key]
                    return
    
    async def view_queue(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Message queue dekhna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not self.messages_queue:
            await update.message.reply_text("📭 **Message queue is empty!**\n\nUse `/addmessage` to add messages.")
            return
        
        queue_text = f"📋 **Message Queue** ({len(self.messages_queue)} messages)\n💾 **Database:** {'MongoDB' if self.db.connected else 'JSON Fallback'}\n\n"
        
        for i, msg in enumerate(self.messages_queue[:10], 1):  # Show first 10
            msg_preview = msg['text'][:40] + "..." if len(msg['text']) > 40 else msg['text']
            button_info = ""
            if msg.get('button'):
                btn = msg['button']
                if 'url' in btn:
                    button_info = f" 🔗[{btn['text']}]"
                else:
                    button_info = f" 🔘[{btn['text']}]"
            
            added_by = msg.get('added_by', 'Unknown')
            queue_text += f"{i}. {msg_preview}{button_info}\n   👤 *Added by: {added_by}*\n\n"
        
        if len(self.messages_queue) > 10:
            queue_text += f"... and **{len(self.messages_queue) - 10}** more messages\n\n"
        
        # Format time display
        hours = self.time_gap // 3600
        minutes = (self.time_gap % 3600) // 60
        seconds = self.time_gap % 60
        
        time_parts = []
        if hours > 0:
            time_parts.append(f"{hours}h")
        if minutes > 0:
            time_parts.append(f"{minutes}m")
        if seconds > 0:
            time_parts.append(f"{seconds}s")
        
        time_text = " ".join(time_parts)
        queue_text += f"⏱️ **Time Gap:** {time_text}\n"
        queue_text += f"🔗 **Connected to:** `{self.channel_id or 'Not connected'}`"
        
        await update.message.reply_text(queue_text, parse_mode='Markdown')
    
    async def clear_queue(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Queue clear karna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not self.messages_queue:
            await update.message.reply_text("📭 **Queue is already empty!**")
            return
        
        cleared_count = len(self.messages_queue)
        self.messages_queue.clear()
        self.save_data()  # MongoDB me save
        await update.message.reply_text(f"✅ **Message queue cleared!**\n🗑️ **Removed {cleared_count} messages**\n💾 **Updated in:** MongoDB Database")
    
    async def run_bot(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Bot run karna - Sandman command"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not self.channel_id:
            await update.message.reply_text("❌ **No channel/group connected!**\n\nUse `/connect` to connect first.")
            return
        
        if not self.messages_queue:
            await update.message.reply_text("❌ **No messages in queue!**\n\nAdd messages first using `/addmessage`")
            return
        
        if self.is_running:
            await update.message.reply_text("⚠️ **Bot is already running!**\n\nUse `/stop` to stop first.")
            return
        
        self.is_running = True
        self.save_data()  # MongoDB me save
        
        # Format time display
        hours = self.time_gap // 3600
        minutes = (self.time_gap % 3600) // 60
        seconds = self.time_gap % 60
        
        time_parts = []
        if hours > 0:
            time_parts.append(f"{hours}h")
        if minutes > 0:
            time_parts.append(f"{minutes}m")
        if seconds > 0:
            time_parts.append(f"{seconds}s")
        
        time_text = " ".join(time_parts)
        
        await update.message.reply_text(
            f"🚀 **Sandman Auto Poster Started!**\n\n"
            f"📊 **Details:**\n"
            f"• **Target:** `{self.channel_id}`\n"
            f"• **Messages:** {len(self.messages_queue)}\n"
            f"• **Time Gap:** {time_text}\n"
            f"• **Database:** {'MongoDB Connected' if self.db.connected else 'JSON Fallback'}\n"
            f"• **Mode:** Auto-post with delete previous\n\n"
            f"✨ *Sandman Bot is now working automatically...*\n"
            f"💡 *Use /stop to stop posting*\n\n"
            f"🌙 **Powered by Sandman**",
            parse_mode='Markdown'
        )
        
        # Start posting in background
        asyncio.create_task(self.post_messages_loop(context.bot))
    
    async def stop_bot(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Bot stop karna - Sandman command"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not self.is_running:
            await update.message.reply_text("⚠️ **Bot is not running!**")
            return
        
        self.is_running = False
        self.save_data()  # MongoDB me save
        await update.message.reply_text(
            "⏹️ **Sandman Auto Poster Stopped!**\n\n"
            "🔄 Bot is no longer posting messages.\n"
            "💡 Use `/run` to start again.\n"
            "💾 Status saved to MongoDB\n\n"
            "🌙 **Sandman Bot Offline**"
        )
    
    async def post_messages_loop(self, bot):
        """Messages post karne ka main loop - Sandman Edition"""
        message_index = 0
        
        while self.is_running and self.messages_queue:
            try:
                # Previous message delete karna
                if self.current_message_id:
                    try:
                        await bot.delete_message(chat_id=self.channel_id, message_id=self.current_message_id)
                        logger.info(f"Sandman Bot: Deleted previous message: {self.current_message_id}")
                    except Exception as e:
                        logger.error(f"Sandman Bot: Error deleting message: {e}")
                
                # Current message get karna
                current_msg = self.messages_queue[message_index % len(self.messages_queue)]
                
                # Message send karna with Sandman signature
                if current_msg['type'] == 'with_button' and current_msg.get('button'):
                    if 'url' in current_msg['button']:
                        keyboard = [[InlineKeyboardButton(
                            current_msg['button']['text'], 
                            url=current_msg['button']['url']
                        )]]
                    else:
                        keyboard = [[InlineKeyboardButton(
                            current_msg['button']['text'], 
                            callback_data=current_msg['button']['callback_data']
                        )]]
                    reply_markup = InlineKeyboardMarkup(keyboard)
                    
                    sent_message = await bot.send_message(
                        chat_id=self.channel_id,
                        text=f"{current_msg['text']}\n\n🌙 *Posted by Sandman*",
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
                else:
                    sent_message = await bot.send_message(
                        chat_id=self.channel_id,
                        text=f"{current_msg['text']}\n\n🌙 *Posted by Sandman*",
                        parse_mode='Markdown'
                    )
                
                self.current_message_id = sent_message.message_id
                logger.info(f"Sandman Bot: Posted message {message_index + 1}: {current_msg['text'][:30]}...")
                
                message_index += 1
                
                # Time gap wait karna
                await asyncio.sleep(self.time_gap)
                
            except Exception as e:
                logger.error(f"Sandman Bot: Error in posting loop: {e}")
                await asyncio.sleep(10)  # Error ke case me 10 sec wait
    
    async def add_admins(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Naya admin add karna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not context.args:
            await update.message.reply_text("""
❌ **Usage:** `/addadmins <user_id>`

**Example:** `/addadmins 123456789`

💡 **How to get User ID:**
• Forward any message from user to @userinfobot
• User ID will be shown

💻 **Run Command:** `sandy python main.py`
            """, parse_mode='Markdown')
            return
        
        try:
            new_admin_id = int(context.args[0])
            if new_admin_id in self.owners:
                await update.message.reply_text("⚠️ **User is already an admin!**")
                return
                
            self.owners.add(new_admin_id)
            self.save_data()  # MongoDB me save
            await update.message.reply_text(f"✅ **New admin added:** `{new_admin_id}`\n👥 **Total admins:** {len(self.owners)}\n💾 **Saved to:** MongoDB", parse_mode='Markdown')
        except ValueError:
            await update.message.reply_text("❌ Please enter a valid user ID (numbers only)!")
    
    async def remove_owner(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Admin remove karna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not context.args:
            await update.message.reply_text("❌ **Usage:** `/removeowner <user_id>`")
            return
        
        try:
            remove_admin_id = int(context.args[0])
            if remove_admin_id in config.OWNERS:  # Original owner ko remove nahi kar sakte
                await update.message.reply_text("❌ **Cannot remove original admin!**")
                return
            
            if remove_admin_id in self.owners:
                self.owners.remove(remove_admin_id)
                self.save_data()  # MongoDB me save
                await update.message.reply_text(f"✅ **Admin removed:** `{remove_admin_id}`\n👥 **Total admins:** {len(self.owners)}\n💾 **Updated in:** MongoDB", parse_mode='Markdown')
            else:
                await update.message.reply_text("❌ **User is not an admin!**")
        except ValueError:
            await update.message.reply_text("❌ Please enter a valid user ID!")
    
    async def status_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Bot status dekhna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        status = "🟢 Running" if self.is_running else "🔴 Stopped"
        
        # Format time display
        hours = self.time_gap // 3600
        minutes = (self.time_gap % 3600) // 60
        seconds = self.time_gap % 60
        
        time_parts = []
        if hours > 0:
            time_parts.append(f"{hours}h")
        if minutes > 0:
            time_parts.append(f"{minutes}m")
        if seconds > 0:
            time_parts.append(f"{seconds}s")
        
        time_text = " ".join(time_parts)
        
        # Connection status
        connection_status = "✅ Connected" if self.channel_id else "❌ Not connected"
        db_status = "✅ MongoDB Connected" if self.db.connected else "⚠️ JSON Fallback"
        
        status_text = f"""
📊 **BOT STATUS REPORT**

**🤖 Bot Status:** {status}
**🔗 Connection:** {connection_status}
**📋 Target:** `{self.channel_id or 'None'}`
**💬 Messages in Queue:** {len(self.messages_queue)}
**⏱️ Time Gap:** {time_text}
**👥 Total Admins:** {len(self.owners)}
**📨 Current Message ID:** {self.current_message_id or 'None'}
**💾 Database:** {db_status}

**👑 Admins:**
{chr(10).join([f"• `{admin_id}`" for admin_id in sorted(self.owners)])}

**🕐 Last Updated:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}

**💻 Run Command:** `sandy python main.py`
        """
        
        await update.message.reply_text(status_text, parse_mode='Markdown')
    
    async def db_stats_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Database statistics dekhna"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        stats = self.db.get_stats()
        
        if stats.get('connected'):
            stats_text = f"""
📊 **DATABASE STATISTICS**

**💾 Database Type:** MongoDB
**🔗 Connection Status:** ✅ Connected
**🗄️ Database Name:** `{stats.get('database', 'N/A')}`
**📋 Collection Name:** `{stats.get('collection', 'N/A')}`
**📝 Total Messages:** {stats.get('total_messages', 0)}
**⚙️ Config Exists:** {'✅ Yes' if stats.get('config_exists') else '❌ No'}

**🌐 MongoDB Features:**
• Automatic data persistence
• JSON fallback support
• Real-time synchronization
• Professional database solution

**🕐 Checked:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}
            """
        else:
            stats_text = f"""
📊 **DATABASE STATISTICS**

**💾 Database Type:** JSON Fallback
**🔗 MongoDB Status:** ❌ Not Connected
**📁 Fallback File:** `{stats.get('json_file', 'N/A')}`
**⚠️ Error:** {stats.get('error', 'Unknown')}

**💡 MongoDB Setup:**
1. Install MongoDB: `pip install pymongo`  
2. Start MongoDB service
3. Update MONGODB_URI in .env file
4. Restart bot with `sandy python main.py`

**🕐 Checked:** {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}
            """
        
        await update.message.reply_text(stats_text, parse_mode='Markdown')

def main():
    """
    Created by: Sandman
    Auto Channel Poster Bot with MongoDB Database
    """
    sandman = SandmanBot()
    
    # Application build karna
    application = Application.builder().token(sandman.bot_token).build()
    
    # Handlers add karna
    application.add_handler(CommandHandler("start", sandman.start_command))
    application.add_handler(CommandHandler("connect", sandman.connect_channel))
    application.add_handler(CommandHandler("test", sandman.test_connection))
    application.add_handler(CommandHandler("setgap", sandman.set_time_gap))
    application.add_handler(CommandHandler("addmessage", sandman.add_message))
    application.add_handler(CommandHandler("addmessage_with_button", sandman.add_message_with_button))
    application.add_handler(CommandHandler("viewqueue", sandman.view_queue))
    application.add_handler(CommandHandler("clearqueue", sandman.clear_queue))
    application.add_handler(CommandHandler("run", sandman.run_bot))
    application.add_handler(CommandHandler("stop", sandman.stop_bot))
    application.add_handler(CommandHandler("addadmins", sandman.add_admins))
    application.add_handler(CommandHandler("removeowner", sandman.remove_owner))
    application.add_handler(CommandHandler("status", sandman.status_command))
    application.add_handler(CommandHandler("dbstats", sandman.db_stats_command))
    
    # Callback handlers
    application.add_handler(CallbackQueryHandler(sandman.button_callback, pattern=r"^(add_|skip_)"))
    application.add_handler(CallbackQueryHandler(sandman.start_button_callback, pattern=r"^(show_|back_to_menu)"))
    
    # Text message handler
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, sandman.handle_button_input))
    
    # Sandman's custom startup message with MongoDB
    print("🌙" + "="*48 + "🌙")
    print("     SANDMAN'S AUTO CHANNEL POSTER BOT")
    print("              WITH MONGODB DATABASE")
    print("🌙" + "="*48 + "🌙")
    print("")
    print("🚀 Bot is starting...")
    print(f"🔑 Bot Token: {config.BOT_TOKEN[:10]}***")
    print(f"👑 Authorized Admins: {config.OWNERS}")
    print(f"💾 Database: {'✅ MongoDB Connected' if sandman.db.connected else '⚠️ JSON Fallback'}")
    if sandman.db.connected:
        print(f"🗄️ DB Name: {config.DATABASE_NAME}")
        print(f"📋 Collection: {config.COLLECTION_NAME}")
    print("")
    print("💻 Run Command: sandy python main.py")
    print("🛠️  Created & Developed by: SANDMAN")
    print("📅 Version: 2024 MongoDB Edition")
    print("")
    print("✨ Bot Status: ONLINE & READY TO SERVE!")
    print("🌙" + "="*48 + "🌙")
    
    # Bot run karna
    try:
        application.run_polling()
    except KeyboardInterrupt:
        print("\n🛑 Bot stopping...")
        sandman.db.close_connection()
        print("🌙 Sandman Bot stopped gracefully!")

if __name__ == '__main__':
    main()
