import asyncio
import time
import threading
from Astandy import StandClient
from Astandy.generated.listeners import MarketplaceRemoteEventListenerOnTradeRequestOpenedUpdate
from Astandy.generated.schemes_pb2 import CreatePurchaseRequestBySaleRequest, GetPlayerInventoryRequest

MAIN_TOKEN = "b784251a4553efd86b654c49c8592a55"
TG_BOT_TOKEN = "8650451449:AAHJmuDZoGSp7EtNf3mf6XDuJqFTLfjFBak"
TG_CHAT_ID = "5653071309"

skin_configurations = {
    44401: {1: 0.85, 2: 0, 3: 0, 4: 2.40},
    81214: {1: 2.12, 2: 0, 3: 0, 4: 10.00},
    240237: {1: 0, 2: 0, 3: 0, 4: 9.50},
    121300: {1: 0, 2: 0, 3: 0, 4: 6.00},
    44003: {1: 0, 2: 0, 3: 0, 4: 12.65},
    220012: {1: 0, 2: 0, 3: 0, 4: 6.99},
    124301: {1: 0, 2: 0, 3: 0, 4: 5.00},
}
SELL_CONFIG = {
    44401: {1: 1.15, 2: 0, 3: 0, 4: 4.00},
    81214: {1: 2.89, 2: 0, 3: 0, 4: 14.00},
    240237: {1: 0, 2: 0, 3: 0, 4: 13.00},
    121300: {1: 0, 2: 0, 3: 0, 4: 8.80},
    44003: {1: 0, 2: 0, 3: 0, 4: 16.99},
    220012: {1: 0, 2: 0, 3: 0, 4: 9.00},
    124301: {1: 0, 2: 0, 3: 0, 4: 6.70},
}

main_client = StandClient(MAIN_TOKEN)

# Кэш баланса
balance_cache = None
balance_cache_time = 0
BALANCE_CACHE_TTL = 0.05  # 50 мс для максимальной скорости

def send_tg_message(text):
    if not TG_BOT_TOKEN or not TG_CHAT_ID:
        return
    try:
        import requests
        url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage"
        requests.post(url, data={"chat_id": TG_CHAT_ID, "text": text}, timeout=3)
    except:
        pass

# =================================================================
#  ПОЛУЧЕНИЕ БАЛАНСА (КЭШ)
# =================================================================
async def get_balance(force=False):
    global balance_cache, balance_cache_time
    
    now = time.time()
    if not force and balance_cache is not None and (now - balance_cache_time) < BALANCE_CACHE_TTL:
        return balance_cache
    
    try:
        request = GetPlayerInventoryRequest()
        response = main_client.raw.InventoryRemoteService.getPlayerInventoryEncryptedResponse(
            await main_client.send_request(
                *main_client.raw.InventoryRemoteService.getPlayerInventoryEncryptedRequest(
                    request, main_client.cipher
                )
            ),
            main_client.cipher
        )
        for currency in response.playerInventory.currencies:
            if currency.currencyId == 102:
                balance_cache = round(currency.value, 2)
                balance_cache_time = now
                return balance_cache
        return 0.0
    except Exception as e:
        return None

# =================================================================
#  БЫСТРАЯ ПОКУПКА
# =================================================================
async def PurchaseSkin(sale_id: str, price: int, skin_id: int, sticker_count: int):
    try:
        start_time = time.time()
        request = CreatePurchaseRequestBySaleRequest(saleId=sale_id)
        raw_response = await main_client.send_request(
            *main_client.raw.MarketplaceRemoteService.createPurchaseRequestBySale2Request(request)
        )
        ping_ms = int((time.time() - start_time) * 1000)
        
        # Получаем баланс ПОСЛЕ покупки
        balance_after = await get_balance(force=True)
        if balance_after is None:
            return None
        
        # Проверяем, изменился ли баланс
        if balance_cache is not None and balance_cache - float(price) == balance_after:
            # РЕАЛЬНАЯ ПОКУПКА
            msg = (
                f"✅ РЕАЛЬНАЯ ПОКУПКА!\n"
                f"🆔 ID скина: {skin_id}\n"
                f"🏷 Наклеек: {sticker_count}\n"
                f"💵 Цена: {price} голды\n"
                f"⏱ Пинг: {ping_ms} мс\n"
                f"💰 Баланс: {balance_after} голды\n"
                f"📉 Потрачено: {price} голды"
            )
            print(f"\n{'='*50}")
            print(msg)
            print(f"{'='*50}\n")
            send_tg_message(msg)
            return raw_response
        else:
            # ФАНТОМ — деньги не списались
            fail_msg = (
                f"❌ ФАНТОМ! ПОКУПКА НЕ СОСТОЯЛАСЬ\n"
                f"🆔 ID скина: {skin_id}\n"
                f"🏷 Наклеек: {sticker_count}\n"
                f"💵 Цена: {price} голды\n"
                f"⏱ Пинг: {ping_ms} мс\n"
                f"💰 Баланс: {balance_after} голды\n"
                f"⚠️ Деньги НЕ списались"
            )
            print(f"\n{'='*50}")
            print(fail_msg)
            print(f"{'='*50}\n")
            send_tg_message(fail_msg)
            return None

    except Exception as e:
        error_msg = f"❌ ОШИБКА ПРИ ПОКУПКЕ {sale_id}: {e}"
        print(error_msg)
        send_tg_message(error_msg)
        return None

# =================================================================
#  ОБРАБОТЧИК ТРЕЙДОВ
# =================================================================
async def ParseTrades(request, config):
    trade_id = request.itemDefinitionId
    price = request.price
    modifications = request.modifications or {}
    
    sticker_count = sum(1 for key in modifications if key.startswith("sticker_"))
    
    if trade_id not in config:
        return

    max_prices = config[trade_id]
    if sticker_count not in max_prices:
        return
        
    max_price = max_prices[sticker_count]
    if max_price == 0:
        return

    if price <= max_price:
        await PurchaseSkin(request.id, price, trade_id, sticker_count)

# =================================================================
#  ПОДПИСКА
# =================================================================
async def SubscribeToTrades(client, skin_config):
    tasks = []
    for skin_id in skin_config.keys():
        try:
            tasks.append(client.subscribe_trade(int(skin_id)))
        except ValueError:
            pass
    await asyncio.gather(*tasks)
    print(f"✅ Подписка на {len(tasks)} скинов")

# =================================================================
#  СОБЫТИЯ
# =================================================================
@main_client.OnConnect()
async def MainClientConnected(client: StandClient, update):
    print("✅ Подключено")
    balance = await get_balance(force=True)
    send_tg_message(f"🚀 Бот запущен. Баланс: {balance if balance else 'Ошибка'}")
    await SubscribeToTrades(client, skin_configurations)

@main_client.MarketplaceRemoteEventListenerOnTradeRequestOpened()
async def MainTradeRequestOpened(client: StandClient, update: MarketplaceRemoteEventListenerOnTradeRequestOpenedUpdate):
    await ParseTrades(update.data.request, skin_configurations)

# =================================================================
#  ТЕЛЕГРАМ
# =================================================================
def telegram_listener():
    if not TG_BOT_TOKEN or not TG_CHAT_ID:
        return
    
    last_update_id = 0
    import requests
    while True:
        try:
            url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/getUpdates?offset={last_update_id + 1}&timeout=30"
            response = requests.get(url, timeout=35)
            if response.status_code == 200:
                updates = response.json().get('result', [])
                for upd in updates:
                    last_update_id = upd['update_id']
                    if 'message' in upd and 'text' in upd['message']:
                        text = upd['message']['text']
                        chat_id = upd['message']['chat']['id']
                        
                        if text.lower() in ['/info', '/start']:
                            balance = None
                            try:
                                loop = asyncio.new_event_loop()
                                asyncio.set_event_loop(loop)
                                balance = loop.run_until_complete(get_balance(force=True))
                                loop.close()
                            except:
                                pass
                            
                            msg = f"💰 Баланс: {balance if balance else 'Ошибка'}\n\n📊 Настройки покупки:\n"
                            for skin_id, max_prices in skin_configurations.items():
                                msg += f"\n🆔 Скин {skin_id}:\n"
                                for sticker, max_price in max_prices.items():
                                    if max_price == 0:
                                        msg += f"   ❌ {sticker} накл.: покупка ОТКЛЮЧЕНА\n"
                                    else:
                                        msg += f"   ✅ {sticker} накл.: до {max_price} голды\n"
                                
                                if skin_id in SELL_CONFIG:
                                    msg += f"\n📤 Продажа:\n"
                                    for sticker, sell_price in SELL_CONFIG[skin_id].items():
                                        if sell_price == 0:
                                            msg += f"   ❌ {sticker} накл.: продажа ОТКЛЮЧЕНА\n"
                                        else:
                                            msg += f"   ✅ {sticker} накл.: за {sell_price} голды\n"
                            
                            try:
                                requests.post(f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage", 
                                              data={"chat_id": chat_id, "text": msg}, timeout=5)
                            except:
                                pass
        except:
            pass
        time.sleep(1)

# =================================================================
#  ЗАПУСК
# =================================================================
async def main():
    print("=" * 40)
    print("🚀 Бот запущен")
    print("=" * 40)
    
    if TG_BOT_TOKEN and TG_CHAT_ID:
        threading.Thread(target=telegram_listener, daemon=True).start()
        print("✅ Telegram-листенер запущен")
    
    await main_client.start()
    await main_client.idle()

if __name__ == "__main__":
    asyncio.run(main())
