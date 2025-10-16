import os
import json
from flask import Flask, request, jsonify
from dotenv import load_dotenv
from openai import OpenAI # <--- ИСПОЛЬЗУЕМ OPENAI
import requests # <--- Нужен для отправки сообщений в Slack



# .env файл
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY") 
SLACK_BOT_TOKEN = os.getenv("SLACK_BOT_TOKEN") 
SLACK_SIGNING_SECRET = os.getenv("SLACK_SIGNING_SECRET")

# Загрузка переменных окружения
load_dotenv()

# Инициализация Flask
app = Flask(__name__)

# Настройка OpenAI API
try:
    openai_client = OpenAI(api_key=OPENAI_API_KEY)
    # Используем GPT-4o или другую доступную модель
    OPENAI_MODEL = 'gpt-4o' 
except Exception as e:
    print(f"Ошибка инициализации OpenAI: {e}")
    openai_client = None

# Секретные данные для Slack
# SLACK_BOT_TOKEN = os.getenv("SLACK_BOT_TOKEN")

# --- СХЕМА ВАШЕЙ БАЗЫ ДАННЫХ ---
DATABASE_SCHEMA = """
Таблица: olap_schema.userheropass
    --"user" varchar(24) NULL,
	--username text NULL,
	--nickname text NULL,
	--firstname text NULL,
	--lastname text NULL,
	--email text NULL,
	--"sex" raw."sex" NULL,
	--birthday text NULL,
	--phonenumber text NULL,
	--userheropass varchar(24) NULL,
	--heropass varchar(24) NULL,
	--hp_name text NULL,
	--hp_starttime timestamp NULL,
	--hp_endtime timestamp NULL,
	--hp_startfreezingday timestamp NULL,
	--hp_endfreezingday timestamp NULL,
	--status text NULL

Таблица: olap_schema.usermarathonevent
  --usermarathonevent varchar(24) NULL,
  --marathonevent varchar(24) NULL,
  --marathon varchar(24) NULL,
  --marathon_name text NULL,
  --"user" varchar(24) NULL,
  --ticketsleft float8 NULL,
  --ticketsreclaimed bool NULL,
  --status raw."usermarathoneventstatus" NULL,
  --iscompleted bool NULL,
  --tasksprogress text NULL,
  --me_startttime timestamp NULL,
  --me_endtime timestamp NULL,
  --marathon_tasks _varchar NULL,
  --marathon_imageurl text NULL,
  --marathon_description text NULL,
  --marathon_duration float8 NULL,
  --marathon_price float8 NULL,
  --club varchar(24) NULL,
  --club_name text NULL
"""

def generate_sql_query(user_prompt: str) -> str:
    """Генерирует SQL-запрос с помощью OpenAI API."""
    if not openai_client:
        return "Ошибка: OpenAI API не инициализирован."

    # Четкий системный промпт для настройки поведения бота
    system_instruction = (
        "Ты — SELECT SQL-бот. Твоя задача — преобразовать запрос на естественном языке "
        "в чистый, готовый к выполнению SQL-запрос, используя ТОЛЬКО предоставленную схему БД. "
        "Не добавляй объяснений, комментариев или других символов, кроме самого SQL-запроса. "
        "Используй ТОЛЬКО 'SELECT' запросы."
    )
    
    # Собираем промпт с данными о схеме
    schema_context = f"Схема базы данных:\n{DATABASE_SCHEMA}\n"
    
    messages = [
        {"role": "system", "content": system_instruction},
        {"role": "user", "content": schema_context},
        {"role": "user", "content": f"Запрос пользователя: {user_prompt}"}
    ]

    try:
        response = openai_client.chat.completions.create(
            model=OPENAI_MODEL,
            messages=messages,
            temperature=0.0 # Низкая температура для точных запросов
        )
        
        sql_output = response.choices[0].message.content.strip()
        
        # Убираем любые блоки кода, которые модель могла добавить
        if sql_output.startswith("```sql"):
            sql_output = sql_output[len("```sql"):].strip()
        if sql_output.endswith("```"):
            sql_output = sql_output[:-len("```")].strip()
            
        return sql_output
    except Exception as e:
        return f"Ошибка при вызове OpenAI API: {e}"

def post_slack_message(channel_id: str, sql_query: str):
    """Отправляет сгенерированный SQL-запрос обратно в Slack."""
    slack_url = "https://slack.com/api/chat.postMessage"
    
    # Форматирование ответа в виде блока кода Slack (Markdown)
    message_text = f"```sql\n{sql_query}\n```"
    
    payload = {
        "channel": channel_id,
        "text": "*Сгенерированный SQL-запрос:*", 
        "blocks": [
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": "*Сгенерированный SELECT SQL-запрос:*"
                }
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": message_text
                }
            }
        ]
    }

    headers = {
        "Authorization": f"Bearer {SLACK_BOT_TOKEN}",
        "Content-Type": "application/json"
    }

    requests.post(slack_url, headers=headers, data=json.dumps(payload))

# --- ОБРАБОТКА СОБЫТИЙ SLACK ---
# Этот роут остается без изменений, так как он зависит только от Flask и Slack
@app.route('/slack/events', methods=['POST'])
def slack_events():
    """Основной обработчик событий от Slack."""
    data = request.json
    
    # 1. Проверка URL (при первой настройке)
    if data and 'challenge' in data:
        return jsonify({'challenge': data['challenge']})

    # 2. Обработка входящего сообщения
    event = data.get('event', {})
    event_type = event.get('type')
    
    # Обрабатываем сообщения, не от ботов
    if event_type == 'message' and 'bot_id' not in event and event.get('subtype') != 'bot_message':
        
        user_prompt = event.get('text', '').strip()
        channel_id = event.get('channel')

        if not user_prompt:
            return "OK", 200

        # Генерируем SQL
        sql_query = generate_sql_query(user_prompt)
        
        # Отправляем ответ в Slack
        post_slack_message(channel_id, sql_query)
        
        return "OK", 200

    return "OK", 200

if __name__ == '__main__':
    app.run(port=3000, debug=True)