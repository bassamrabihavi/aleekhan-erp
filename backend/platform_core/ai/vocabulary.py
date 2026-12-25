"""Ordinary words of a question about orders, serials, plan and stock (PHASE_11 / 11.3).

The filter keeps these words. Any other word may be a name: a person who may see customers confirms the text,
for everybody else the word is replaced (``ai/outbound.py``). A word that is missing here only costs a
confirmation, a name that is listed here would be sent, so names of people, companies and places never belong
here.
"""

from __future__ import annotations

from typing import Final

_FA = """
می‌شوند نمی‌شوند می‌رسد می‌رسند نمی‌رسد می‌کنند می‌دهد می‌خواهد بشود برسد رسید رسیده خطر معرض موقع به‌موقع
شیفت صبح شب عصر ماشین‌آلات تجهیزات مشکل علت دلیل نتیجه مرحله مراحل وجود موجود کامل ناقص کافی فوری مهم
مهمترین اولویت مقصد نام از به با در را برای تا که و یا اگر آیا چه چرا چند چقدر چطور چگونه کی کجا کدام
کدامیک کجاست این آن اینها آنها همین
    همان همه هر هیچ دیگر بعد قبل بین روی زیر بالای طبق مورد درباره دربارهی مربوط
شامل بدون فقط هنوز الان اکنون حالا امروز فردا دیروز هفته ماه سال روز ساعت دقیقه جاری آینده گذشته اول آخر
آخرین اولین بعدی قبلی جدید قدیمی یک دو سه چهار پنج شش هفت هشت نه ده است هست نیست هستند نیستند
    بود بودند شد
شده شدند شود میشود
    نمیشود نشده دارد دارند ندارد دارم داریم داشت خواهد باشد باید میخواهم بگو بگویید بده
بدهید نشان لطفا سلام ممنون من ما شما او چیست کیست کنید کن کرد کرده میکند است؟ لازم ممکن درست دقیق خلاصه
فهرست لیست جزئیات توضیح مقایسه جمع مجموع کل تعداد مقدار حداقل حداکثر بیشتر کمتر بیشترین کمترین زیاد کم عدد
تا درصد سفارش سفارشها سفارشهای شماره کد ردیف ردیفها ردیفهای قلم اقلام سریال سریالها سریالهای سریالش محصول
محصولات مدل نوع مشتری مشتریان برند وضعیت تاریخ موعد تحویل تعهد تعهدها تعهدات تعهدهای قطعی موقت ثبت تایید
تاییدشده لغو لغوشده آزاد آزادشده باز بسته تغییر تغییرات نسخه رویداد رویدادها رویدادهای ردیابی سابقه
تاریخچه برنامه برنامهریزی تولید خط خطوط بار ظرفیت گلوگاه گلوگاهها نفر نفرساعت ماشین دستگاه تاخیر دیر دیرتر
زود عقب جلو زمان زمانبندی شروع پایان درحال انجام مانده باقیمانده محدودیت محدودیتها ریسک موجودی موجودیاش
انبار ماده مواد کالا متریال رزرو رزروشده دردسترس متر کیلو گرم کیلوگرم عددی واحد تازه قدیمیترین سیستم گزارش
پاسخ پرسش سوال داده دادهها اطلاعات منبع
"""
_EN = """
a an the of to in on at by for from with and or if is are was were be been has have had do does did not no
yes it its this that these those what which when where why how who many much long far there their they we
our you your i me my please show tell give list find get explain compare summary summarize details about
all any each every only still now today tomorrow yesterday week month year day days hour hours minute
minutes current next last first latest new old late later early earlier before after between until since
more less most least total count number quantity order orders line lines serial serials product products
code codes style customer customers brand status date dates due delivery commitment commitments firm
tentative confirmed released cancelled open closed change changes version versions event events tracking
history plan planning production capacity load bottleneck bottlenecks person persons machine machines
delay delayed risk schedule scheduled start end finished remaining constraint constraints stock material
materials inventory reserved free available unit units meter meters kilogram piece pieces warehouse system
report answer question data source sources
"""


def _words(text: str) -> frozenset[str]:
    return frozenset(w.strip("؟") for w in text.split())


KNOWN_WORDS: Final = _words(_FA) | _words(_EN)
SUFFIXES: Final = ("هایی", "های", "ها", "ی", "ش", "اش", "شان", "را", "م", "ام", "s")  # noqa: RUF001
PLURALS: Final = ("های", "ها", "را")  # noqa: RUF001
# Words that cannot be a name by themselves. Every other listed word is shown to a person who may not see
# customers, because a customer can be called «تولید جدید» and the filter may not tell him.
GRAMMAR: Final = _words(
    """
    کجاست از به با در را برای تا که و یا اگر آیا چه چرا چند چقدر چطور چگونه کی کجا کدام کدامیک این آن اینها
    آنها همین همان همه هر هیچ بین طبق درباره دربارهی بدون فقط هنوز است هست نیست هستند نیستند بود بودند شد
    شده شدند
    شود
    میشود نمیشود می‌شوند نمی‌شوند نشده دارد دارند ندارد باشد باید من ما شما او چیست کیست میکند می‌کنند لطفا
    a an the of to in on at by for from with and or if is are was were be been has have had do does did not no
    it its this that these those what which when where why how who many much there their they we our you your
    i me my please
    """
)
UNITS: Final = _words(
    """
    عدد عددی متر سانتیمتر میلیمتر کیلو کیلوگرم گرم واحد دقیقه ساعت روز هفته ماه سال درصد نفر نفرساعت جفت دست
    piece pieces unit units meter meters kilogram kilograms minute minutes hour hours day days week weeks
    percent persons
    """
)
# Words before small numbers of a list («هفته 12 و 13 و 14») and before clock times.
LABELS: Final = _words(
    """
    هفته ماه روز ساعت شیفت خط ردیف قلم مرحله نسخه
    week weeks month months day days hour hours shift shifts line lines row rows item items step steps version
    versions
    """
)
TIME_WORDS: Final = _words("ساعت زمان شروع پایان شیفت صبح شب عصر time hour hours start end shift")
DIGIT_WORDS: Final = {
    w: str(d)
    for d, group in enumerate(
        "صفر zero|یک one|دو two|سه three|چهار four|پنج five|شش six|هفت seven|هشت eight|نه nine".split("|")
    )
    for w in group.split()
}
