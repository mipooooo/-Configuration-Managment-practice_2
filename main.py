import argparse # для парсинга агрументов командной строки
import sys 
import os # модуль для работы с ОС
import tarfile # модуль для работы с архивами tar
import tempfile # модуль для создания врменных файлов и директорий
import urllib.request # загрузка файлов через url адреса

visited_pkg= set()
cyclic_depend = set()
curr_chain = set()


def get_loader_order(pkgs, pkg_name, pkg_version=None, filter_string=None):
    visited = set()
    load_order = []
    
    def visit(pkg_name, depth=0, max_depth=50):
        if depth > max_depth or pkg_name in visited:
            return 
        
        pkg = find_pkgs(pkgs, pkg_name,pkg_version)
        if not pkg:
            return 
        
        visited.add(pkg_name)
        deps = extract_depend(pkg)
        for dep in deps:
            if dep and dep!=pkg_name:
                visit(dep, depth+1, max_depth)
        if pkg_name not in load_order:
            load_order.append(pkg_name)
    visit(pkg_name)
    return load_order

def show_load_order(load_order, pkgs):
    print("Порядок загрузки зависимостей")
    for i, pkg_name in enumerate(load_order, 1):
        pkg = find_pkgs(pkgs, pkg_name)
        version = pkg["V"][0] if pkg and "V" in pkg else "?"
        print(f"{i:2d}. {pkg_name}-{version}")
    
def build_tree(pkgs, pkg_name, pkg_version=None, filter_string=None, depth=0, max_depth=50):
    global visited_pkg, cyclic_depend, curr_chain
    if depth>max_depth:
        return None
    
    if pkg_name in curr_chain:
        cyclic_depend.add(pkg_name)
        return {"name": pkg_name, "version": "?", "cyclic": True, "dependencies": []}
    
    if pkg_name in visited_pkg:
        return None
    
    visited_pkg.add(pkg_name)
    curr_chain.add(pkg_name)
    
    pkg = find_pkgs(pkgs, pkg_name, pkg_version)
    if not pkg:
        curr_chain.remove(pkg_name)
        return {"name": pkg_name, "version": "not found", "dependencies": []}
    
    if filter_string and filter_string in pkg_name:
        curr_chain.remove(pkg_name)
        return {"name": pkg_name, "version": pkg["V"][0] if "V" in pkg else "?", "filtered": True, "dependencies": []}
    
    deps = extract_depend(pkg)
    depends = []
    
    for dep in deps:
        if dep and dep!=pkg_name:
            dep_tree = build_tree(pkgs, dep, None, filter_string, depth + 1, max_depth)
            if dep_tree:
                depends.append(dep_tree)
    curr_chain.remove(pkg_name)
    
    return {"name": pkg_name, "version": pkg["V"][0] if "V" in pkg else "?", 
            "dependencies": depends}

def print_dep_tree(tree, prefix="", is_last=True):
    if not tree:
        return 
    connector = "└── " if is_last else "├── "
    extension = "    " if is_last else "│   "
    
    pkg_str = f"{tree['name']}-{tree.get("version", "?")}"
    if tree.get('cyclic'):
            pkg_str += " [ЦИКЛ]"
    if tree.get('filtered'):
            pkg_str += " [ФИЛЬТР]"
    if tree.get('cached'):
            pkg_str += " [кеш]"
    if tree.get('version') == 'not found':
            pkg_str += " [НЕ НАЙДЕН]"
            
    print(prefix + connector + pkg_str)
    
    deps = tree.get("dependencies", [])
    for i, dep in enumerate(deps):
        is_last_dep = i == len(deps) - 1
        print_dep_tree(dep, prefix + extension, is_last_dep)

def parse_test_repo(file_path):
    pkgs = []
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        curr_pkg = {}
        for line in content.splitlines():
            line = line.strip()
            if not line:
                if curr_pkg:
                    pkgs.append(curr_pkg)
                    curr_pkg = {}
                continue
            if ':' in line:
                key, val = line.split(':', 1)
                key = key.strip()
                val = val.strip()
                if key == "Package":
                    curr_pkg["P"] = [val]
                elif key == "Version":
                    curr_pkg["V"] = [val]
                elif key == "Depends":
                    # Разбиваем зависимости по пробелам
                    deps = [d.strip() for d in val.split() if d.strip()]
                    curr_pkg["D"] = deps
        if curr_pkg:
            pkgs.append(curr_pkg)
    except Exception as e:
        print(f"Ошибка чтения тестового репозитория: {e}")
        return []
    
    return pkgs




# функция обработки ошибок 
def error_proccesing(args):
    # проверка пути к репизторию
    if args.repo_path and not args.repo_path.startswith(('http://', 'https://')):
        if not os.path.exists(args.repo_path):
            print(f"Ошибка: Локальный путь репозитория '{args.repo_path}' не найден")
            sys.exit(1)
        if not args.test_repo and not args.repo_mode:
            print(f"Ошибка: При использовании локального репозитория '{args.repo_path}' обязательно указание режима работы")
            sys.exit(1)
    # проверка формата версии
    if args.package_version and '.' not in args.package_version:
        print(f"Ошибка: Некорректный формат версии пакета {args.package_version}")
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
    parser.add_argument("--test-repo", action="store_true", help="Режим тестового репозитория (пакеты A-Z).")
    parser.add_argument("--load-order", action="store_true", help="Показать порядок загрузки зависимостей.")
    parser.add_argument("--compare-apk", action="store_true", help="Сравнить с реальным APK менеджером.")
    
    try:
        args = parser.parse_args()
    except SystemExit as e:
        return
    
    error_proccesing(args)
    print("Ошибки не были выявлены")
    
    global visited_pkg, cyclic_depend, curr_chain
    visited_pkg = set()
    cyclic_depend = set()
    curr_chain = set()
    
    if args.test_repo and args.repo_path:
            print(f"Используется тестовый репозиторий: {args.repo_path}")
            pkgs = parse_test_repo(args.repo_path)
            if not pkgs:
                print("Ошибка: не удалось загрузить тестовый репозиторий")
                sys.exit(1)
            print(f"Загружено пакетов из тестового репозитория: {len(pkgs)}")
    else:
        # Стандартная обработка Alpine репозитория
        if args.repo_path.startswith(("http://", "https://")):
            index_path = download_repo(args.repo_path)
        else:
            index_path = args.repo_path
                
        content = extract_index(index_path)
        pkgs = parse_apk(content)
        print(f"Загружено пакетов из репозитория: {len(pkgs)}")
    
    pkg = find_pkgs(pkgs, args.package_name, args.package_version) # поиск пакета по имени и версии
    if not pkg:
        print(f"Ошибка: {args.package_name} пакет не найден в репозитории")
        sys.exit(1)
        
    print(f"Построение графа зависимостей для: {args.package_name}")
    dep_tree = build_tree(pkgs, args.package_name, args.package_version, args.filter_string)
    
    print("Результаты анализа")
    print(f"Пакет: {args.package_name}")
    if args.package_version:
        print(f"Запрошенная версия: {args.package_version}")
        print(f"Фактическая версия: {pkg['V'][0] if 'V' in pkg else '?'}")
    else:
        print(f"Версия: {pkg['V'][0] if 'V' in pkg else '?'}")
    
    if cyclic_depend:
        print(f"Обнаружены циклические зависимости: {', '.join(cyclic_depend)}")

    deps = extract_depend(pkg) # извлечение и очистка прямых зависимостей
    print("Прямые зависимости:")
    if deps:
        for dep in deps:
            print(dep)
    else:
        print("Нет прямых зависимостей")
    
    
    if args.filter_string:
        print(f"Применен фильтр: '{args.filter_string}'")
    
    if args.tree_output:
        print("Дерево зависимостей")
        if dep_tree:
            print_dep_tree(dep_tree)
        else:
            print("Дерево зависимостей не построено")
            
    if args.load_order:
        load_order = get_loader_order(pkgs, args.package_name, args.package_version, args.filter_string)
        show_load_order(load_order, pkgs)
        
        if args.compare_apk:
            print("СРАВНЕНИЕ С APK")
            print("APK может показывать другой порядок из-за:")
            print("- Разных алгоритмов разрешения зависимостей")
            print("- Проверок конфликтов версий")
            print("- Оптимизаций для параллельной загрузки")
    

if __name__ == "__main__":
    main()