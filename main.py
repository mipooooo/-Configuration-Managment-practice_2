import argparse
import sys
import os


def error_proccesing(args):
    if args.repo_path and not args.repo_path.startswith(('http://', 'https://')):
        if not os.path.exists(args.repo_path):
            print(f"Ошибка: Локальный путь репозитория '{args.repo_path}' не найден")
            sys.exit(1)
    if args.package_version and '.' not in args.package_version:
        print(f"Ошибка: Некорректный формат версии пакета {args.package_version}")
        sys.exit(1)
    if args.repo_path and not args.repo_mode:
        print(f"Ошибка: При использовании репозитория {args.repo_path} обязательно указание режима работы")
        sys.exit(1)
    
    
def main():
    parser = argparse.ArgumentParser()
    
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