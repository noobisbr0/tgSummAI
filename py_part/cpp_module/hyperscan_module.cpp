// unable to fix cpplint warning:
// no explicitly declared copyright 
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>
#include <hs/hs.h>
#include <iostream>
#include <string>
#include <vector>
#include <algorithm>
#include <functional>
#include <iomanip>
#include <sstream>

namespace py = pybind11;

std::string cleanWord(const std::string& word) {
    if (word.empty()) return word;
    std::string result = word;
    const std::string punctuation = "!?:;,";
    // удаляем знаки препинания с начала
    while (!result.empty() &&
              punctuation.find(result[0])
              != std::string::npos) {
        result.erase(0, 1);
    }
    // с конца
    while (!result.empty()
        && punctuation.find(result.back())
        != std::string::npos) {
        result.pop_back();
    }
    return result;
}

// структура для хранения информации о совпадении
struct MatchInfo {
    int pattern_id;
    uint64_t from;
    uint64_t to;
};

// callback функция для hyperscan
static int onMatch(unsigned id, unsigned long long from,
                   unsigned long long to, unsigned flags, void* ctx) {
    std::vector<MatchInfo>* matches = static_cast<std::vector<MatchInfo>*>(ctx);
    matches->push_back({ static_cast<int>(id), from, to });
    return 0;
}
// unable to fix cpplint warning:
// uint64_t != unsigned long long
// on linux

// функция для получения хэша (первые 7 цифр)
std::string getShortHash(const std::string& word) {
    std::hash<std::string> hasher;
    size_t hash_value = hasher(word);

    // Конвертируем в шестнадцатеричный формат
    std::stringstream ss;
    ss << std::hex << hash_value;
    std::string hash_str = ss.str();

    // Если длина больше 7 символов — обрезаем
    if (hash_str.length() > 7) {
        hash_str = hash_str.substr(0, 7);
    } else {
        // Если меньше 7 символов — дополняем нулями слева
        hash_str = std::string(7 - hash_str.length(), '0') + hash_str;
    }

    return hash_str;
}


std::vector<std::string> hyperscan_process(
    const int N,
    const std::vector<std::string>& original_words) {
    std::vector<std::string> result;

    // Проверка входных данных
    if (N <= 0 || static_cast<size_t>(N) > original_words.size()) {
        result.push_back("ERROR: Invalid input parameters");
        return result;
    }

    std::vector<std::string> words(N);

    for (int i = 0; i < N; ++i) {
        words[i] = cleanWord(original_words[i]);
    }

    std::vector<std::string> patterns = {
        // 0: числа длиной 1-100 (отдельные группы по длине)
        R"(^\d{1,100}$)",
        // 1: даты (все форматы в одной группе)
        R"(^(\d{1,2}[\.\-]\d{1,2}[\.\-]\d{2,4}|\d{1,2}[\.\-]\d{1,2}[\.\-]\d{2})$)",
        // 2: номера телефонов
        R"(^\+\d{1,3}(\(\d+\))?[\d\-]*\d+$)",
        // 3: адреса электронной почты
        R"(^[^@]+@[^@]+\.[^@]+$)",
        // 4: числа с минусами в середине (до 10 групп)
        R"(^\d+(\-\d+){1,10}$)",
        // 5: даты со слешами
        R"(^\d{1,2}[/\\]\d{2,4}$)",
        // 6: координаты (числа с точкой)
        R"(^\d+\.\d+$)",
        // 7: строки с точками (до 10 точек)
        R"(^[^.]*(\.[^.]*){1,10}$)",
        // 8: строки с числами, -, и слешами
        R"(^[\d/\-\\]+$)"
    };

    std::vector<std::string> pattern_names = {
        "number", "date", "phone", "email", "dashed_numbers",
        "slash_date", "coordinate", "dotted_string", "mixed_slash_dash"
    };

    hs_database_t* database = nullptr;
    hs_compile_error_t* compile_err = nullptr;

    std::vector<const char*> pattern_ptrs;
    std::vector<unsigned int> flags;
    std::vector<unsigned int> ids;

    for (size_t i = 0; i < patterns.size(); ++i) {
        pattern_ptrs.push_back(patterns[i].c_str());
        flags.push_back(HS_FLAG_DOTALL | HS_FLAG_SINGLEMATCH);
        ids.push_back(static_cast<unsigned int>(i));
    }

    hs_error_t err = hs_compile_multi(pattern_ptrs.data(),
        flags.data(),
        ids.data(), static_cast<unsigned int>(patterns.size()),
        HS_MODE_BLOCK, nullptr, &database, &compile_err);

    if (err != HS_SUCCESS) {
        std::string error_msg = "compile error: ";
        if (compile_err) {
            error_msg += compile_err->message;
            hs_free_compile_error(compile_err);
        }
        result.push_back(error_msg);
        return result;
    }

    // scratch пространство
    hs_scratch_t* scratch = nullptr;
    err = hs_alloc_scratch(database, &scratch);
    if (err != HS_SUCCESS) {
        result.push_back("error scratch making");
        hs_free_database(database);
        return result;
    }

    for (size_t i = 0; i < words.size(); ++i) {
        const auto& word = words[i];
        if (word.empty()) {
            // если слово пустое после очистки
            result.push_back(original_words[i]);
            continue;
        }

        std::vector<MatchInfo> matches;
        err = hs_scan(database, word.c_str(),
                static_cast<unsigned int>(word.length()),
                0, scratch, onMatch, &matches);

        if (err != HS_SUCCESS) {
            // при ошибке скана выводим исходное слово
            result.push_back(original_words[i]);
            continue;
        }

        if (matches.empty()) {
            // если нет совпадений - выводим исходное
            result.push_back(original_words[i]);
        } else {
            bool matched = false;
            for (const auto& match : matches) {
                if (match.pattern_id < 0 ||
                    static_cast<size_t>(match.pattern_id)
                     >= pattern_names.size()) {
                    continue;
                }

                std::string pattern_name =
                    pattern_names[match.pattern_id];
                std::string group_name;

                if (pattern_name == "number") {
                    // для чисел отдельные группы по длине
                    size_t length = word.length();
                    group_name = "number_len_" + std::to_string(length);
                    matched = true;
                } else if (pattern_name == "dashed_numbers") {
                    // для чисел с тире - группы по количеству тире
                    int dash_count =
                    static_cast<int>(std::count(word.begin(),
                    word.end(), '-'));

                    group_name = "dashed_" + std::to_string(dash_count);
                    matched = true;
                } else if (pattern_name == "dotted_string") {
                    // для строк с точками - группы по количеству точек
                    int dot_count =
                    static_cast<int>(std::count(word.begin(),
                    word.end(), '.'));

                    group_name = "dotted_" + std::to_string(dot_count);
                    matched = true;
                } else if (pattern_name == "coordinate") {
                    // для координат - специальная обработка
                    group_name = "coordinate";
                    matched = true;
                } else {
                    // для остальных масок - обычные группы
                    group_name = pattern_name;
                    matched = true;
                }

                if (matched) {
                    // получаем хэш и выводим результат
                    std::string short_hash = getShortHash(word);
                    result.push_back(group_name + "_" + short_hash);
                    break;
                }
            }

            if (!matched) {
                // если почему-то не нашли группу - выводим само слово
                result.push_back(original_words[i]);
            }
        }
    }

    // освобождаем ресурсы
    if (scratch) {
        hs_free_scratch(scratch);
    }
    if (database) {
        hs_free_database(database);
    }

    return result;
}

PYBIND11_MODULE(hyperscan_module, m) {
    m.doc() = "Hyperscan regular expression matching for Python";
    m.def("hyperscan_process", &hyperscan_process,
          "Scan multiple texts with multiple patterns using Hyperscan\n\n"
          "Args:\n"
          "    N: Number of words to process\n"
          "    original_words: List of words to analyze\n\n"
          "Returns:\n"
          "    List of processed results with pattern names and hashes",
          py::arg("N"), py::arg("original_words"));
}
