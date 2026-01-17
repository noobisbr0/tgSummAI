from transformers import AutoTokenizer, AutoModelForTokenClassification
from transformers import pipeline
import time
import hashlib

tokenizer = AutoTokenizer.from_pretrained(
    "stepanom/XLMRoberta-base-amazon-massive-NER")
model = AutoModelForTokenClassification.from_pretrained(
    "stepanom/XLMRoberta-base-amazon-massive-NER")

data_dict = dict()
data_groups = set()

nlp = pipeline("ner", model=model, tokenizer=tokenizer, grouped_entities=True)

example = ("В городе москва, на улице ленина, 15,"
           " находится офис компании 'рога и копыта'."
           " директором этой организации является иванов иван иванович."
           " он известен своей строгой дисциплиной "
           "и высокими требованиями к сотрудникам. в офисе "
           "также работает петров петр петрович, занимающий"
           " должность главного бухгалтера. его кабинет находится на"
           " третьем этаже, рядом с кабинетом сидорова сидора сидоровича,"
           " который отвечает за it-отдел. на улице советская,"
           " 20, расположена компания 'зелёный сад'. её генеральным"
           " директором является кузнецов кузьма кузьмич. он"
           " часто проводит встречи с клиентами в конференц-зале,"
           " который находится на втором этаже. в компании также"
           " работает смирнов сергей сергеевич, занимающий"
           " должность менеджера по продажам. его кабинет находится"
           " на первом этаже, рядом с кабинетом"
           " васильева василия васильевича, который отвечает"
           " за маркетинг. на улице пушкина, 10,"
           " находится офис компании 'синий океан'."
           " директором этой организации является лебедев"
           " леонид леонидович. он известен своей креативностью"
           " и инновационным подходом к бизнесу."
           " в офисе также работает николаев николай николаевич,"
           " занимающий должность главного инженера."
           " его кабинет находится на четвёртом этаже,"
           " рядом с кабинетом федорова фёдора фёдоровича,"
           " который отвечает за логистику.")

_ = nlp(example)  # cold start

print("Исходный текст:")
print(example)

start = time.perf_counter()
ner_results = nlp(example)
end = time.perf_counter()
print(f"Elapsed: {end - start:.9f} seconds")

ans = example
offset = 0

# Сортируем результаты по позиции start (прямой порядок)
ner_results = sorted(ner_results, key=lambda x: x['start'])

for k in ner_results:
    # Создаем хеш на основе слова
    original_word = k['word'].strip()
    hash_input = original_word
    hash_object = hashlib.blake2b(hash_input.encode())
    seven_digit_hash = hash_object.hexdigest()[:7]

    # Формируем замену: название_группы_7значныйхеш
    replacement = k['entity_group'] + '_' + seven_digit_hash
    data_groups.add(k['entity_group'])
    data_dict[seven_digit_hash] = original_word

    print(
        f"Заменяем: '{original_word}' -> '{replacement}'"
        f" (позиции {k['start']}:{k['end']})")

    # Определяем точные границы для замены
    start_pos = k['start'] + offset
    end_pos = k['end'] + offset

    # Проверяем, что мы заменяем именно то, что ожидаем
    expected_text = ans[start_pos:end_pos]
    if expected_text != original_word:
        print(
            f"  ВНИМАНИЕ: ожидали '{original_word}',"
            f" но в тексте '{expected_text}'")
        # Пытаемся найти правильную позицию
        if original_word in ans[start_pos:start_pos + len(original_word) + 5]:
            # Ищем точное совпадение рядом
            found_pos = ans.find(
                original_word,
                start_pos,
                start_pos +
                len(original_word) +
                5)
            if found_pos != -1:
                start_pos = found_pos
                end_pos = found_pos + len(original_word)
                print(
                    "  Найдено точное совпадение"
                    f" на позициях {found_pos}:{end_pos}")

    # Выполняем замену
    if start_pos < len(ans) and end_pos <= len(ans):
        ans = ans[:start_pos] + replacement + ans[end_pos:]
        offset += len(replacement) - (end_pos - start_pos)
    else:
        print(
            f"Ошибка: позиции {start_pos}:{end_pos} "
            f"выходят за границы текста длиной {len(ans)}")

print("\nСловарь для восстановления:")
for hash_key, word in data_dict.items():
    print(f"  {hash_key}: '{word}'")

print("\nТекст с заменами:")
print(ans)


def restore_entities_comprehensive(text, data_dict, data_groups):
    """
    Комплексное восстановление сущностей
    """
    restored_text = text

    # Ищем все возможные замены
    for hash_key, original_word in data_dict.items():
        for group in data_groups:
            replacement = group + '_' + hash_key
            # Заменяем все вхождения
            restored_text = restored_text.replace(replacement, original_word)

    return restored_text


# Тестируем восстановление
print("\n" + "=" * 50)
print("ТЕСТ ВОССТАНОВЛЕНИЯ:")

print("Текст с заменами:")
print(ans)

# Используем комплексное восстановление
restored_text = restore_entities_comprehensive(ans, data_dict, data_groups)
print("\nВосстановленный текст:")
print(restored_text)

# Проверяем, что все замены восстановились корректно
print("\nПРОВЕРКА ВОССТАНОВЛЕНИЯ:")
success_count = 0
for hash_key, original_word in data_dict.items():
    if original_word in restored_text:
        print(f"✓ '{original_word}' успешно восстановлено")
        success_count += 1
    else:
        print(f"✗ '{original_word}' НЕ восстановилось в тексте!")

print(f"\nИтог: {success_count}/{len(data_dict)} сущностей восстановлено")

# Сравнение с исходным текстом
print("\nСРАВНЕНИЕ С ИСХОДНЫМ ТЕКСТОМ:")
if restored_text == example:
    print("✓ Текст полностью восстановлен!")
else:
    print("✗ Текст восстановлен с отличиями")
    # Найдем различия
    for i, (orig_char, rest_char) in enumerate(zip(example, restored_text)):
        if orig_char != rest_char:
            print(f"  Различие на позиции {i}: '{orig_char}' != '{rest_char}'")
            break
    if len(example) != len(restored_text):
        print(
            f"  Разная длина: исходный {
                len(example)}, восстановленный {
                len(restored_text)}")
