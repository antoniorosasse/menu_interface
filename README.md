# Menu Interface — portfólio BusqueCNPJ

Hub em Django que apresenta o portfólio do Sistema Arosasse e monitora a
saúde dos serviços publicados do BusqueCNPJ.

## Funcionalidades

- Cards e páginas de detalhe dos projetos, com stack, destaques e imagens.
- Health check dos serviços com cache em memória e indicador de status.
- Página de fontes públicas por projeto.
- Tema claro/escuro persistido no navegador e layout responsivo.
- Página própria de manutenção configurável por ambiente.

## Stack

- Django 6.1, Python 3.13
- Bootstrap 5.3 e Bootstrap Icons
- Gunicorn + Nginx em produção
- CSS próprio com tokens de tema claro/escuro

## Estrutura

```text
menu_project/   configuração Django (settings, urls, wsgi)
core/           views, conteúdo dos projetos, templates e testes
static/         CSS, JavaScript e imagens do portfólio
```

## Como rodar local

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # preencha SECRET_KEY e demais variáveis
python manage.py migrate
python manage.py runserver
```

## Testes

```bash
python manage.py test
```

## Relacionados

- [BusqueCNPJ](https://busquecnpj.com.br/)
- [AS/400 Interface](https://as400.busquecnpj.com.br/)
