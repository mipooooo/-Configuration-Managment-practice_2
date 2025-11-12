import argparse # для парсинга агрументов командной строки
import sys 
import os # модуль для работы с ОС
import tarfile # модуль для работы с архивами tar
import tempfile # модуль для создания врменных файлов и директорий
import urllib.request # загрузка файлов через url адреса
import subprocess # необходим для вызова внешнего d2

visited_pkg= set() #множество уже посещенных пакетов
cyclic_depend = set() # множество пакетов, учавствующих в цикл. зависимостях 
curr_chain = set() # текущая цепочка зависимостей 


def generate_d2(tree, node_set=None, edges_list=None):
    '''
    рекурсивно обходит дерево зависимостей и генерирует структуру для D2 файла
    tree: дерево зависимостей
    node_set: множество узлов (пакетов)
    edges_list: список стрелок (зависимостей)
    '''
    if not tree: # если дерево пустое, возвращаем текущие данные
        return node_set, edges_list
    
    # инциализиурем множества, если они не переданы
    if node_set is None:
        node_set = set()
    if edges_list is None:
        edges_list = []
    
    # извлекаем имя и версию пакета из текущего дерева
    pkg_name = tree['name']
    pkg_version = tree.get('version', '?')
    
    # пропускаем циклические узлы (они будут показаны только как стрелки)
    if tree.get('cyclic'):
        return node_set, edges_list
    
    # создаем простое определение узла в формате D2
    node_def = f'"{pkg_name}"'
    node_set.add(node_def)
    
    # обрабатываем зависимости
    for dep in tree.get('dependencies', []):
        if not dep:
            continue
        dep_name = dep['name']
        
        # создаем стрелку завивисимости в формате D2
        edge = f'"{pkg_name}" -> "{dep_name}"'
        
        # для циклических зависимостей добавляем специальный стиль
        if dep.get('cyclic'):
            edge += ' { style.stroke-dash: 3 }'
        
        edges_list.append(edge) # добавляем стрелку в список стрелок
        
        # рекурсивно обрабатываем зависимости, если они не циклические и не отфильтрованы
        if not dep.get('filtered') and not dep.get('cyclic'):
            generate_d2(dep, node_set, edges_list)
    
    return node_set, edges_list # возращаем собранные узлы и связи

def output_d2_graph(dep_tree, pkg_name):
    # создает D2 файл и генерирует изображение графа завивимостей
    
    nodes, edges = generate_d2(dep_tree) # генерируем узлы и связи

    # формируем D2-код
    d2_output = 'direction: right\n\n' # устанавливаем направление графа: справа налево
    d2_output += "// Nodes (Packages)\n" # комментарий для узлов
    d2_output += "\n".join(sorted(list(nodes))) # добавляем отсортированные узлы
    d2_output += "\n\n" 
    d2_output += "// Edges (Dependencies)\n" # комментарий для связей
    d2_output += "\n".join(edges) # добавляем все связи
    print('Текстовое предтавление дерева')
    print(d2_output)
    
    # формируем имя входного файла
    output_file = f'dependency_graph_{pkg_name}.svg'
    d2_path = None # переменная, храняющая путь к временному файлу
    
    
    try:
        # создаем временные D2 файл
        with tempfile.NamedTemporaryFile(mode='+w', delete=False, suffix='.d2', encoding='utf-8') as tmp_file:
            tmp_file.write(d2_output)
            d2_path = tmp_file.name # сохраняем путь к временному файлу
        print(f"Попытка сгенерировать изображение в SVG")

        # вызываем D2 компилятор для преобразования D2 файла в SVG
        res = subprocess.run(
            ["d2", d2_path, output_file], # команда: d2 входной файл выходной файл
            capture_output=True, # перехватываем ошибки 
            text=True, # работаем с текстом, а не байтами 
            check=False #не вызываем исключение при ошибке
        )
        if res.returncode == 0:
            print(f"Изображение графа сохранено в файл: {output_file}")
            print(f"Для просмотра откройте файл: {os.path.abspath(output_file)}")
    except FileNotFoundError: # компилятор D2 не найден
        print(f"Ошибка: Компилятор 'd2' не найден")
    except Exception as e: # любая другая ошибка
        print(f"Произошла непредвиденная ошибка при вызове D2: {e}")
    finally:
        # очистка временного файла
        if d2_path and os.path.exists(d2_path):
            os.remove(d2_path)
    
def get_loader_order(pkgs, pkg_name, pkg_version=None, filter_string=None):
    # определеяет порядок загрузки зависимостей
    visited = set() # множество посещенных пакетов
    load_order = [] # список пакетов в порядке загрузки
    
    # рекурсиваная функция обхода зависимостей
    def visit(pkg_name, depth=0, max_depth=50):
        if depth > max_depth or pkg_name in visited: # защита от бесконечной рекурсии
            return 
        
        pkg = find_pkgs(pkgs, pkg_name,pkg_version)# ищем пакет
        if not pkg: # пакет не найден
            return 
        
        visited.add(pkg_name) # помечаем пакет как посещенный
        deps = extract_depend(pkg) # извлекаем зависимости пакета
        for dep in deps: # рекурсивно посещаем все зависимости
            if dep and dep!=pkg_name: #пропускаем пустые и самозависимости
                visit(dep, depth+1, max_depth)
        if pkg_name not in load_order: # если пакет еще не в списке
            load_order.append(pkg_name)
    visit(pkg_name) # начинаем обход с указанного пакета
    return load_order # возвращаем порядок загрузки

def show_load_order(load_order, pkgs):
    # выводит порядок загрузки зависимостей в форматированном виде
    print("Порядок загрузки зависимостей")
    for i, pkg_name in enumerate(load_order, 1): # нумеруем, начиная с 1
        pkg = find_pkgs(pkgs, pkg_name) # ищем информацию о пакете
        version = pkg["V"][0] if pkg and "V" in pkg else "?" # узнаем версию
        print(f"{i:2d}. {pkg_name}-{version}") # форматированный вывод 
    
def build_tree(pkgs, pkg_name, pkg_version=None, filter_string=None, depth=0, max_depth=50):
    # рекурсивно строим дерево зависимостей
    global visited_pkg, cyclic_depend, curr_chain
    if depth>max_depth: # защита от бесконечной рекурсии
        return None
    
    # обнаружение циклических зависимостей
    if pkg_name in curr_chain:
        cyclic_depend.add(pkg_name) # добавляем в множество циклических
        return {"name": pkg_name, "version": "?", "cyclic": True, "dependencies": []}
    
    # чтобы избежать дублирования проверяем посещен пакет или нет 
    if pkg_name in visited_pkg:
        return None
    
    # помечаем пакет как посещенный и добавляем в цепочку
    visited_pkg.add(pkg_name)
    curr_chain.add(pkg_name)
    
    # ищем информацию о пакете
    pkg = find_pkgs(pkgs, pkg_name, pkg_version)
    if not pkg:
        curr_chain.remove(pkg_name) # если пакет не найден, убираем из текущей цепочки 
        return {"name": pkg_name, "version": "not found", "dependencies": []}
    
    # применяем фильтр, если указан
    if filter_string and filter_string in pkg_name:
        curr_chain.remove(pkg_name) # убираем из текущей цепочки
        return {"name": pkg_name, "version": pkg["V"][0] if "V" in pkg else "?", "filtered": True, "dependencies": []}
    
    # извлекаем зависимости
    deps = extract_depend(pkg)
    depends = []
    
    # рекурсивно строим деревья для всех зависимостей
    for dep in deps:
        if dep and dep!=pkg_name: # пропускаем пустые и самозависимости
            dep_tree = build_tree(pkgs, dep, None, filter_string, depth + 1, max_depth)
            if dep_tree: 
                depends.append(dep_tree) # если дерево успешно построилось, то добавляем в список зависимостей
    curr_chain.remove(pkg_name) # убираем пакет из текущей цепочки
    
    # возвращаем дерево
    return {"name": pkg_name, "version": pkg["V"][0] if "V" in pkg else "?", 
            "dependencies": depends}

def print_dep_tree(tree, prefix="", is_last=True):
    # рекурсивно выводим дерево зависимостей в формате ASCII
    if not tree:
        return 
    connector = "└── " if is_last else "├── " # символ для текущего узла
    extension = "    " if is_last else "│   " # символ для дочерних узлов
    
    # добавляем метки
    pkg_str = f"{tree['name']}-{tree.get("version", "?")}"
    if tree.get('cyclic'):
            pkg_str += " [ЦИКЛ]"
    if tree.get('filtered'):
            pkg_str += " [ФИЛЬТР]"
    if tree.get('cached'):
            pkg_str += " [кеш]"
    if tree.get('version') == 'not found':
            pkg_str += " [НЕ НАЙДЕН]"
            
    print(prefix + connector + pkg_str) # выводим текущий узел
    
    # рекурсивно выводим всех зависимости
    deps = tree.get("dependencies", [])
    for i, dep in enumerate(deps):
        is_last_dep = i == len(deps) - 1 # определяем последняя ли она
        print_dep_tree(dep, prefix + extension, is_last_dep)


def parse_test_repo(file_path):
    # парсит тестовый репозиторий из файла
    pkgs = []
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        curr_pkg = {} # текущий пакет
        for line in content.splitlines(): # разбиваем на строки
            line = line.strip() 
            if not line: # если пустая строка - разделитель пакетов
                if curr_pkg: # если есть текущий пакет
                    pkgs.append(curr_pkg) # добавляем пакет и сбрасываем текущий
                    curr_pkg = {}
                continue
            if ':' in line: # если строка: ключ:значение 
                key, val = line.split(':', 1) # раздеаем ключ и значение 
                key = key.strip() 
                val = val.strip()
                if key == "Package": # если это имя пакета 
                    curr_pkg["P"] = [val] # сохраняем в формате APKINDEX
                elif key == "Version": # если это версия пакета
                    curr_pkg["V"] = [val] # сохраняем в формате APKINDEX
                elif key == "Depends":
                    # Разбиваем зависимости по пробелам
                    deps = [d.strip() for d in val.split() if d.strip()]
                    curr_pkg["D"] = deps # сохраняем в формате APKINDEX
        if curr_pkg: # если остался необработанный пакет, то  добавляем его в список
            pkgs.append(curr_pkg)
    except Exception as e:
        print(f"Ошибка чтения тестового репозитория: {e}")
        return []
    
    return pkgs # возвращаем список пакетов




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
        args = parser.parse_args() # парсим аргументы
    except SystemExit as e:
        return
    
    error_proccesing(args)
    print("Ошибки не были выявлены")
    
    # инициализируем и очищаем глобальные переменные
    global visited_pkg, cyclic_depend, curr_chain
    visited_pkg = set()
    cyclic_depend = set()
    curr_chain = set()
    
    # загрузка данных репозитория
    if args.test_repo and args.repo_path:
        # обработка тестового репозитория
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
            index_path = args.repo_path # используем локальный путь
                
        content = extract_index(index_path) # извлекаеv ARKINDEX из архива
        pkgs = parse_apk(content) # парсим ARKINDEX
        print(f"Загружено пакетов из репозитория: {len(pkgs)}")
    
    # поиск указанного пакета в репозитории
    pkg = find_pkgs(pkgs, args.package_name, args.package_version) # поиск пакета по имени и версии
    if not pkg:
        print(f"Ошибка: {args.package_name} пакет не найден в репозитории")
        sys.exit(1)
        
    print(f"Построение графа зависимостей для: {args.package_name}")
    # строим дерево завивисимостей 
    dep_tree = build_tree(pkgs, args.package_name, args.package_version, args.filter_string)
    
    print("Результаты анализа")
    print(f"Пакет: {args.package_name}")
    if args.package_version:
        print(f"Запрошенная версия: {args.package_version}")
        print(f"Фактическая версия: {pkg['V'][0] if 'V' in pkg else '?'}")
    else:
        print(f"Версия: {pkg['V'][0] if 'V' in pkg else '?'}") # только фактическая версия
    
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
    
    # вывод результатов в различных формах 
    if dep_tree:
        if args.tree_output: # если запрошен ASCII формат
            print("Дерево зависимостей")
            print_dep_tree(dep_tree)
        output_d2_graph(dep_tree, args.package_name)
    else:
        print("Дерево зависимостей не построено")
    

if __name__ == "__main__":
    main()