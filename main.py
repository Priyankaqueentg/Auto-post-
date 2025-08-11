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
    
    async def error_handler(self, update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Global error handler for bot"""
        logger.error(f"Exception while handling an update: {context.error}")
        
        if "message is not modified" in str(context.error).lower():
            logger.info("Message content is already the same - ignoring error")
            return
        
        if "bad request" in str(context.error).lower():
            logger.warning(f"Bad request error: {context.error}")
            return
        
        if update and hasattr(update, 'callback_query') and update.callback_query:
            try:
                await update.callback_query.answer("Something went wrong, please try again.")
            except Exception:
                pass
    
    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Single start message with photo, intro, and inline buttons"""
        user_id = update.effective_user.id
        chat_type = update.effective_chat.type
        
        if not self.is_owner(user_id):
            await update.message.reply_text("❌ Access denied! Only authorized users can use this bot.")
            return
        
        # Combined intro + menu text for photo caption
        caption_text = """
🤍 **Your** **ultimate** **solution**
🍁 **Auto** **channel** **management**
🪐 **MongoDb-powered**
🌟 **intelligent** **posting**

💻 **Made** **By** : **Sm** ⏳
            """
        
        # Inline keyboard with 2 buttons
        keyboard = [
            [
                InlineKeyboardButton("📋 Commands", callback_data="show_commands"),
                InlineKeyboardButton("📊 Status", callback_data="show_status")
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        # Send single photo message with everything
        try:
            message = await context.bot.send_photo(
                chat_id=update.effective_chat.id,
                photo="https://i.pinimg.com/736x/64/6e/88/646e88bcd9b6e0fdee20e25234227086.jpg",
                caption=caption_text,
                reply_markup=reply_markup,
                parse_mode='Markdown'
            )
            
            # Group me auto delete (1 minute)
            if chat_type in [ChatType.GROUP, ChatType.SUPERGROUP]:
                asyncio.create_task(self.auto_delete_message(context.bot, update.effective_chat.id, message.message_id, 60))
                
        except Exception as e:
            logger.error(f"Error sending photo: {e}")
            # Fallback: send text message with buttons if photo fails
            message = await update.message.reply_text(
                caption_text,
                reply_markup=reply_markup,
                parse_mode='Markdown'
            )
            
            # Group me auto delete (1 minute)
            if chat_type in [ChatType.GROUP, ChatType.SUPERGROUP]:
                asyncio.create_task(self.auto_delete_message(context.bot, update.effective_chat.id, message.message_id, 60))
    
    async def start_button_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle start message inline buttons - EDIT CAPTION ONLY"""
        query = update.callback_query
        user_id = query.from_user.id
        
        if not self.is_owner(user_id):
            await query.answer("❌ Access denied!")
            return
        
        data = query.data
        
        try:
            await query.answer()
            
            if data == "show_commands":
                commands_text = """
📋 **ALL COMMANDS**

**Setup Commands:**
• `/connect <id>` - Connect channel/group
• `/test` - Test connection
• `/setgap <sec>` - Time gap between posts

**Message Commands:**  
• `/addmessage <text>` - Add message (auto button prompt)
• `/viewqueue` - View all messages
• `/clearqueue` - Clear all messages

**Control Commands:**
• `/run` - Start auto posting  
• `/stop` - Stop posting
• `/status` - Bot status
• `/dbstats` - Database statistics

**Admin Commands:**
• `/addadmins <user_id>` - Add admin
• `/removeadmin <user_id>` - Remove admin

🌙 **Created by Sandman**
                """
                
                back_keyboard = [
                    [
                        InlineKeyboardButton("📊 Status", callback_data="show_status"),
                        InlineKeyboardButton("💾 Stats", callback_data="show_db_stats")
                    ],
                    [
                        InlineKeyboardButton("🔙 Back", callback_data="back_to_menu")
                    ]
                ]
                back_reply_markup = InlineKeyboardMarkup(back_keyboard)
                
                # EDIT CAPTION INSTEAD OF MESSAGE TEXT
                await query.edit_message_caption(
                    caption=commands_text,
                    reply_markup=back_reply_markup,
                    parse_mode='Markdown'
                )
            
            elif data == "show_status":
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
                
                back_keyboard = [
                    [
                        InlineKeyboardButton("📋 Commands", callback_data="show_commands"),
                        InlineKeyboardButton("💾 Stats", callback_data="show_db_stats")
                    ],
                    [
                        InlineKeyboardButton("🔙 Back", callback_data="back_to_menu")
                    ]
                ]
                back_reply_markup = InlineKeyboardMarkup(back_keyboard)
                
                # EDIT CAPTION INSTEAD OF MESSAGE TEXT
                await query.edit_message_caption(
                    caption=status_text,
                    reply_markup=back_reply_markup,
                    parse_mode='Markdown'
                )
            
            elif data == "show_db_stats":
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
                
                back_keyboard = [
                    [
                        InlineKeyboardButton("📋 Commands", callback_data="show_commands"),
                        InlineKeyboardButton("📊 Status", callback_data="show_status")
                    ],
                    [
                        InlineKeyboardButton("🔙 Back", callback_data="back_to_menu")
                    ]
                ]
                back_reply_markup = InlineKeyboardMarkup(back_keyboard)
                
                # EDIT CAPTION INSTEAD OF MESSAGE TEXT
                await query.edit_message_caption(
                    caption=stats_text,
                    reply_markup=back_reply_markup,
                    parse_mode='Markdown'
                )
            
            elif data == "back_to_menu":
                caption_text = """
🤍 **Your** **ultimate** **solution**
🍁 **Auto** **channel** **management**
🪐 **MongoDb-powered**
🌟 **intelligent** **posting**

💻 **Made** **By** : **Sm** ⏳
                """
                
                keyboard = [
                    [
                        InlineKeyboardButton("📋 Commands", callback_data="show_commands"),
                        InlineKeyboardButton("📊  Status", callback_data="show_status")
                    ]
                ]
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                # EDIT CAPTION INSTEAD OF MESSAGE TEXT
                await query.edit_message_caption(
                    caption=caption_text,
                    reply_markup=reply_markup,
                    parse_mode='Markdown'
                )
                
        except Exception as e:
            logger.error(f"Error in start button callback: {e}")
            try:
                await query.answer("Something went wrong, please try again.")
            except:
                pass
    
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
        """Enhanced message add karna with inline button prompt"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        if not context.args:
            await update.message.reply_text("""
❌ **Usage:** `/addmessage <your message>`

**Example:**
`/addmessage Hello World! This is my message.`

**Note:** After adding message, bot will ask if you want to add inline button.
            """, parse_mode='Markdown')
            return
        
        message_text = " ".join(context.args)
        
        if len(message_text) > 4000:
            await update.message.reply_text("❌ Message too long! Maximum 4000 characters allowed.")
            return
        
        # Store message temporarily for button prompt
        temp_message_id = f"temp_msg_{user_id}_{len(self.messages_queue)}"
        context.user_data[temp_message_id] = {
            'text': message_text,
            'added_by': update.effective_user.first_name,
            'timestamp': datetime.now(timezone.utc).isoformat()
        }
        
        # Ask for inline button
        button_prompt = f"""
📝 **Message Added:** `{message_text[:100]}{'...' if len(message_text) > 100 else ''}`

🔘 **Do you want to add an inline button to this message?**
        """
        
        keyboard = [
            [
                InlineKeyboardButton("✅ Yes, Add Button", callback_data=f"add_inline_btn_{temp_message_id}"),
                InlineKeyboardButton("❌ No, Skip Button", callback_data=f"skip_inline_btn_{temp_message_id}")
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            button_prompt,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )
    
    async def add_message_with_button(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Legacy function - redirect to main addmessage"""
        await update.message.reply_text(
            "💡 **Use `/addmessage` instead!**\n\n"
            "The `/addmessage` command now automatically asks if you want to add inline buttons.\n\n"
            "**Example:** `/addmessage Hello World!`",
            parse_mode='Markdown'
        )
    
    async def button_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Enhanced inline button callbacks handle karna"""
        query = update.callback_query
        user_id = query.from_user.id
        
        if not self.is_owner(user_id):
            await query.answer("❌ Access denied!")
            return
        
        data = query.data
        
        try:
            await query.answer()
            
            # Handle inline button prompts from addmessage
            if data.startswith("add_inline_btn_"):
                temp_msg_id = data.replace("add_inline_btn_", "")
                context.user_data[f'adding_button_to_{temp_msg_id}'] = True
                
                await query.edit_message_text(
                    "📝 **Step 1: Button Text**\n\n"
                    "Please send the text you want to show on the button:\n\n"
                    "**Examples:**\n"
                    "• `Visit Website`\n"
                    "• `Join Channel`\n"
                    "• `Get More Info`\n"
                    "• `Subscribe Now`\n\n"
                    "💡 *Send your button text now:*",
                    parse_mode='Markdown'
                )
            
            elif data.startswith("skip_inline_btn_"):
                temp_msg_id = data.replace("skip_inline_btn_", "")
                temp_msg = context.user_data.get(temp_msg_id)
                
                if temp_msg:
                    # Add as simple message without button
                    message_data = {
                        'text': temp_msg['text'],
                        'type': 'simple',
                        'added_by': temp_msg['added_by'],
                        'timestamp': temp_msg['timestamp']
                    }
                    
                    self.messages_queue.append(message_data)
                    self.save_data()
                    
                    await query.edit_message_text(
                        f"✅ **Message added successfully!**\n\n"
                        f"📝 **Message:** `{temp_msg['text'][:100]}{'...' if len(temp_msg['text']) > 100 else ''}`\n"
                        f"📊 **Total messages:** {len(self.messages_queue)}\n"
                        f"💾 **Saved to:** MongoDB Database",
                        parse_mode='Markdown'
                    )
                    
                    # Clean up temp data
                    del context.user_data[temp_msg_id]
                    
        except Exception as e:
            logger.error(f"Error in button callback: {e}")
            try:
                await query.answer("Something went wrong, please try again.")
            except:
                pass
    
    async def handle_button_input(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle button text/URL input - Enhanced version"""
        user_id = update.effective_user.id
        if not self.is_owner(user_id):
            return
        
        message_text = update.message.text.strip()
        
        # Check for new inline button flow
        for key in list(context.user_data.keys()):
            if key.startswith('adding_button_to_'):
                temp_msg_id = key.replace('adding_button_to_', '')
                temp_msg = context.user_data.get(temp_msg_id)
                
                if temp_msg:
                    # Step 1: Got button text, now ask for URL
                    context.user_data[f'button_text_for_{temp_msg_id}'] = message_text
                    context.user_data[f'waiting_url_for_{temp_msg_id}'] = True
                    
                    await update.message.reply_text(
                        f"✅ **Button Text Set:** `{message_text}`\n\n"
                        f"🔗 **Step 2: Button URL**\n\n"
                        f"Please send the URL for the button:\n\n"
                        f"**Examples:**\n"
                        f"• `https://google.com`\n"
                        f"• `https://t.me/yourchannel`\n"
                        f"• `https://youtube.com/@channel`\n\n"
                        f"💡 *Send the URL now:*",
                        parse_mode='Markdown'
                    )
                    
                    del context.user_data[key]  # Remove the adding_button_to key
                    return
            
            elif key.startswith('waiting_url_for_'):
                temp_msg_id = key.replace('waiting_url_for_', '')
                button_text = context.user_data.get(f'button_text_for_{temp_msg_id}')
                temp_msg = context.user_data.get(temp_msg_id)
                
                if temp_msg and button_text:
                    # Validate URL
                    if message_text.startswith(('http://', 'https://', 't.me/')):
                        # Create message with button
                        message_data = {
                            'text': temp_msg['text'],
                            'type': 'with_button',
                            'button': {
                                'text': button_text,
                                'url': message_text
                            },
                            'added_by': temp_msg['added_by'],
                            'timestamp': temp_msg['timestamp']
                        }
                        
                        self.messages_queue.append(message_data)
                        self.save_data()
                        
                        await update.message.reply_text(
                            f"✅ **Message with button added successfully!**\n\n"
                            f"📝 **Message:** `{temp_msg['text'][:100]}{'...' if len(temp_msg['text']) > 100 else ''}`\n"
                            f"🔘 **Button Text:** `{button_text}`\n"
                            f"🔗 **Button URL:** `{message_text}`\n"
                            f"📊 **Total messages:** {len(self.messages_queue)}\n"
                            f"💾 **Saved to:** MongoDB Database",
                            parse_mode='Markdown'
                        )
                        
                        # Clean up temp data
                        del context.user_data[temp_msg_id]
                        del context.user_data[f'button_text_for_{temp_msg_id}']
                        del context.user_data[key]
                        return
                    else:
                        await update.message.reply_text(
                            "❌ **Invalid URL format!**\n\n"
                            "Please use a valid URL starting with:\n"
                            "• `https://`\n"
                            "• `http://`\n"
                            "• `t.me/`\n\n"
                            "**Example:** `https://google.com`"
                        )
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
                        text=f"{current_msg['text']}",
                        reply_markup=reply_markup,
                        parse_mode='Markdown'
                    )
                else:
                    sent_message = await bot.send_message(
                        chat_id=self.channel_id,
                        text=f"{current_msg['text']}",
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

💻 **Run Command:** `python main.py`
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
            await update.message.reply_text("❌ **Usage:** `/removeadmin <user_id>`")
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
4. Restart bot with `python main.py`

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
    application.add_handler(CommandHandler("removeadmin", sandman.remove_owner))
    application.add_handler(CommandHandler("status", sandman.status_command))
    application.add_handler(CommandHandler("dbstats", sandman.db_stats_command))
    
    # Callback handlers
    application.add_handler(CallbackQueryHandler(sandman.button_callback, pattern=r"^(add_inline_btn_|skip_inline_btn_)"))
    application.add_handler(CallbackQueryHandler(sandman.start_button_callback, pattern=r"^(show_|back_to_menu)"))
    
    # Text message handler
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, sandman.handle_button_input))
    
    # ERROR HANDLER
    application.add_error_handler(sandman.error_handler)
    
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
    print("💻 Run Command: python main.py")
    print("🛠️  Created & Developed by: SANDMAN")
    print("📅 Version: 2024 MongoDB Edition")
    print("")
    print("✅ Bot Status: ONLINE & READY TO SERVE!")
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
