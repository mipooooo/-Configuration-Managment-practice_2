import argparse # для парсинга агрументов командной строки
import sys 
import os # модуль для работы с ОС
import tarfile # модуль для работы с архивами tar
import tempfile # модуль для создания врменных файлов и директорий
import urllib.request # загрузка файлов через url адреса
import gzip # модуль для работы с сжатыми файлами gzip


# функция обработки ошибок 
def error_proccesing(args):
    # проверка пути к репизторию
    if args.repo_path and not args.repo_path.startswith(('http://', 'https://')):
        if not os.path.exists(args.repo_path):
            print(f"Ошибка: Локальный путь репозитория '{args.repo_path}' не найден")
            sys.exit(1)
    # проверка формата версии
    if args.package_version and '.' not in args.package_version:
        print(f"Ошибка: Некорректный формат версии пакета {args.package_version}")
        sys.exit(1)
    # проверка указания мода работы с репозиторием
    if args.repo_path and not args.repo_mode:
        print(f"Ошибка: При использовании репозитория {args.repo_path} обязательно указание режима работы")
        sys.exit(1)

# функция загрузки файла APKINDEX.tar.gz
def download_repo(url):
    tmp_dir = tempfile.mkdtemp() # создаем временную директорию
    target_file = os.path.join(tmp_dir, "APKINDEX.tar.gz")  # формируем полный путь к временной файлу
    index_url = url.rstrip("/") + "/APKINDEX.tar.gz" # формируем полный url к файлу 
    try:
        # открываем url и создаем временный файл для записи
        with urllib.request.urlopen(index_url) as response, open(target_file, "wb") as out_file:
            out_file.write(response.read())
    except Exception as e:
        print(f"Ошибка: не удалось скачать файл. Прична: {e}")
        sys.exit(1)
    if not os.path.exists(target_file) or os.path.getsize(target_file) == 0:
        print("Ошибка: файл не был скачан или пуст.")
        sys.exit(1)

    return target_file # возвращаем путь к скачанному временному файлу

def extract_index(file_path):
    data = b"" # инициалзиация для хранения двоичных данных индекса
    try:
        # открываем tar архив, режим r:gz - читать с декомпрессией gzip
        with tarfile.open(file_path, "r:gz") as tar:
            for elem in tar.getmembers():
                if elem.name.endswith("APKINDEX"): # ищем файл с именем APKINDEX
                    file = tar.extractfile(elem) # получаем объект файла из архива
                    data = file.read() # читаем данные
                    break
    except Exception as e:
        print(f"Ошибка: не удалось распаковать файл. Причина {e}")
    
    if not data:
        print("Ошибка: файл не найден")
    
    return data.decode("utf-8") # декодируем двочиные данные 
    
def parse_apk(content):
    pkgs = [] 
    current = {}
    for line in content.splitlines(): 
        if not line.strip(): 
            if current: # если в словаре что-то есть, то добавляем собранный словарь в пакет
                pkgs.append(current)
                current ={}
            continue
        key = line[0] # ключ - первый символ строки
        value = line[2:].strip() # значение - это остаток строки, пропуская ":"
        # обработка повторяющихся ключей
        if key not in current:
            current[key] = [value]
        else:
            current[key].append(value)
    if current:
        pkgs.append(current) # добавляем последний пакет, если файл закончился без пустой строки
    return pkgs 

# функция поиска пакета по имени и версии
def find_pkgs(pkgs, name, version=None):
    for pkg in pkgs:
        pkg_name = pkg["P"][0] if "P" in pkg else "" # извлекаем имя пакета
        pkg_version = pkg["V"][0] if "V" in pkg else "" # извлекаем версию пакета
        if pkg_name == name:
            if version is None or version in pkg_version:
                return pkg
    return None

# функция извлечения и очистки зависимостей
def extract_depend(pkg):
    deps = pkg["D"] if "D" in pkg else [] # получаем список зависимостей 
    if not deps:
        return []
    deps_cleaned = [] # список для хранения очищенных имен зависимостей
    for dep in deps:
        for d in dep.split():
            # очистка от операторов версии
            deps_cleaned.append(d.split(">")[0].split("<")[0]) 
    return deps_cleaned


def main():
    parser = argparse.ArgumentParser()
    
    # определение всех аргументов cli
    parser.add_argument("package_name", type=str, help="Имя анализируемого пакета.")
    parser.add_argument("-r", "--repo-path", type=str, help="URL-адрес репозитория или путь к файлу тестового репозитория.")
    parser.add_argument("-m", "--repo-mode",choices=['local', 'clone'], type=str, help="Режим работы с репозиторием.")
    parser.add_argument("-v", "--package-version", type=str, help="Версия пакета.")
    parser.add_argument("--tree-output", action="store_true", help="Режим вывода зависимостей в формате ASCII-дерева.")
    parser.add_argument("-f", "--filter-string", type=str, help="Подстрока для фильтрации пакетов.")
    
    
    try:
        args = parser.parse_args()
    except SystemExit as e:
        return
    
    error_proccesing(args)
    print("Ошибки не были выявлены")
    
    if args.repo_path.startswith(("http://", "https://")):
        index_path = download_repo(args.repo_path) # скачивание по url
    else:
        index_path = args.repo_path # используем локальный путь
    
    content = extract_index(index_path) # распаковка и чтение одержимого индекса
    pkgs = parse_apk(content) # парсинг содержимого в список словарей
    
    pkg = find_pkgs(pkgs, args.package_name, args.package_version) # поиск пакета по имени и версии
    if not pkg:
        print(f"Ошибка: {args.package_name} пакет не найден в репозитории")
        sys.exit(1)

    deps = extract_depend(pkg) # извлечение и очистка прямых зависимостей
    
    # вывод результатов
    print(f"Пакет: {args.package_name}")
    print(f"Версия: {pkg["V"][0] if "V" in pkg else "?"}")
    print("Прямые зависимости:")
    if deps:
        for dep in deps:
            print(dep)
    else:
        print("Нет прямых зависимостей")
    
    params = vars(args)
    parameters = []
    for key, value in params.items():
        param_dict ={
            "name" : key,
            "value" : value 
        }
        parameters.append(param_dict)
    
    print("Минимальный прототип. Его параметры:")
    print(*parameters)
    

if __name__ == "__main__":
    main()