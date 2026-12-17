# ~/menu_interface/core/tests.py
"""
Testes do menu/portfolio e da pagina de detalhe.

O health check dos apps remotos e mockado: teste nao faz requisicao de rede.
A landing comercial saiu daqui e mora no cnpj_interface (/site/); o que
sobra neste site e' o portfolio (menu) e as paginas de detalhe/health.
"""
import json
import socket
import urllib.error
from unittest.mock import patch

from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import NoReverseMatch, reverse

from core import views
from core.views import (
    CACHE_KEY_PREFIX,
    CACHE_TTL,
    CACHE_TTL_OFFLINE,
    FONTES_CEP,
    FONTES_EMPRESAS,
    FONTES_IBGE,
    FONTES_RFB,
    HEALTH_TIMEOUT,
    LIMIAR_LENTO_MS,
    PORTFOLIO_URL,
)

SAUDE_OK = {'status': 'online', 'code': 200, 'ms': 10, 'erro': None}


class _RespostaFalsa:
    """Resposta minima de urlopen para os testes sem rede."""

    def __init__(self, status=200, body=b'{}'):
        self.status = status
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class FontesDeDadosTests(TestCase):
    """Cada card declara as bases publicas de onde saem os dados."""

    def setUp(self):
        p = patch('core.views._check_health_deep_cached', return_value=SAUDE_OK)
        p.start()
        self.addCleanup(p.stop)

    # -------------------------------------------------- estrutura
    def test_todas_as_fontes_tem_curto_nome_url_e_obs(self):
        for fonte in FONTES_EMPRESAS:
            with self.subTest(fonte=fonte.get('nome')):
                for chave in ('curto', 'nome', 'url', 'obs'):
                    self.assertTrue(fonte.get(chave), f'{chave} vazio em {fonte}')
                self.assertTrue(fonte['url'].startswith('https://'), fonte['url'])

    def test_sem_url_repetida(self):
        urls = [f['url'] for f in FONTES_EMPRESAS]
        self.assertEqual(len(urls), len(set(urls)), 'fonte duplicada na lista')

    def test_grupos(self):
        self.assertEqual(FONTES_EMPRESAS, FONTES_RFB + FONTES_CEP + FONTES_IBGE)
        # 2 da RFB + 4 de CEP/geo + 1 do IBGE
        self.assertEqual(len(FONTES_RFB), 2)
        self.assertEqual(len(FONTES_CEP), 4)
        self.assertEqual(len(FONTES_IBGE), 1)

    # -------------------------------------------------- card no menu
    def test_menu_mostra_a_fonte_de_cada_card_de_empresas(self):
        resp = self.client.get(reverse('core:menu'))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        for fonte in FONTES_EMPRESAS:
            self.assertIn(fonte['url'], html)
            self.assertIn(fonte['curto'], html)

    def test_card_sem_fonte_nao_renderiza_a_linha(self):
        """IBM i e o card de demonstracao nao tem base externa: sem 'Dados'."""
        resp = self.client.get(reverse('core:menu'))
        html = resp.content.decode()
        # 4 cards com fonte: consulta, chat de empresas, proximidade e estatisticas
        self.assertEqual(html.count('class="fontes-linha"'), 4)

    def test_botoes_de_todos_os_cards_ficam_no_rodape(self):
        """Os botoes de cada card vao num bloco .card-acoes no rodape.

        O corpo do card e' coluna flex e o bloco usa margin-top:auto; como os
        cards da mesma linha tem a mesma altura (h-100), o topo dos botoes fica
        alinhado entre o card da esquerda, o do meio e o da direita.
        """
        resp = self.client.get(reverse('core:menu'))
        html = resp.content.decode()
        total = sum(len(secao['projetos']) for secao in resp.context['secoes'])
        self.assertEqual(html.count('d-flex gap-2 card-acoes'), total)
        # CSS que garante o alinhamento
        self.assertIn('.card-acoes {', html)
        self.assertIn('margin-top: auto;', html)
        self.assertIn('flex: 1 1 auto;', html)

    def test_descricao_da_secao_tem_o_mesmo_tamanho_do_titulo(self):
        """A descricao da secao usa o mesmo font-size do titulo (.secao-titulo).

        Antes ficava em 0.82rem e --text-muted, e parecia apagada ao lado do
        titulo em 1.05rem.
        """
        resp = self.client.get(reverse('core:menu'))
        html = resp.content.decode()
        self.assertIn('.secao-desc {', html)
        trecho = html[html.index('.secao-desc {'):]
        trecho = trecho[:trecho.index('}')]
        self.assertIn('font-size: 1.05rem;', trecho)
        self.assertIn('color: var(--text);', trecho)

    # -------------------------------------------------- cards de CNPJ
    def test_menu_mostra_os_quatro_cards_de_cnpj(self):
        resp = self.client.get(reverse('core:menu'))
        html = resp.content.decode()
        for nome in ('Consulta Empresas', 'Chat com IA · Empresas',
                     'Empresas por proximidade', 'Estatísticas da base'):
            with self.subTest(card=nome):
                self.assertIn(nome, html)
        self.assertIn('/proximidade/', html)
        self.assertIn('/estatisticas/', html)

    def test_ordem_dos_cinco_cards_em_destaque(self):
        """4 cards de CNPJ seguidos do card deste site (o 5o em destaque)."""
        resp = self.client.get(reverse('core:menu'))
        secao = resp.context['secoes'][0]
        self.assertEqual(
            [p['id'] for p in secao['projetos']],
            ['cnpj', 'chat_empresas', 'proximidade', 'estatisticas', 'menu'],
        )
        self.assertFalse(secao['compacto'])

    def test_cards_de_ibmi_ficam_na_secao_secundaria(self):
        resp = self.client.get(reverse('core:menu'))
        html = resp.content.decode()
        self.assertIn('Outros projetos em produção (IBM i · DB2)', html)
        self.assertIn('card-compacto', html)
        secundaria = resp.context['secoes'][1]
        self.assertTrue(secundaria['compacto'])
        self.assertEqual([p['id'] for p in secundaria['projetos']], ['as400', 'chat_pessoas'])

    def test_detalhe_de_proximidade_e_estatisticas_respondem_200(self):
        for projeto_id in ('proximidade', 'estatisticas'):
            with self.subTest(projeto=projeto_id):
                resp = self.client.get(reverse('core:detalhe_projeto', args=[projeto_id]))
                self.assertEqual(resp.status_code, 200)

    # -------------------------------------------------- pagina de detalhe
    def test_detalhe_do_cnpj_lista_todas_as_fontes(self):
        resp = self.client.get(reverse('core:detalhe_projeto', args=['cnpj']))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode()
        self.assertIn('Fontes de dados', html)
        for fonte in FONTES_EMPRESAS:
            self.assertIn(fonte['nome'], html)
            self.assertIn(fonte['obs'], html)

    def test_detalhe_do_ibmi_nao_tem_secao_de_fontes(self):
        resp = self.client.get(reverse('core:detalhe_projeto', args=['as400']))
        self.assertEqual(resp.status_code, 200)
        self.assertNotIn('Fontes de dados', resp.content.decode())

    def test_detalhe_de_projeto_inexistente_da_404(self):
        resp = self.client.get(reverse('core:detalhe_projeto', args=['nao-existe']))
        self.assertEqual(resp.status_code, 404)


class PortfolioTests(TestCase):
    """Raiz deste site: sempre o portfolio (o produto tem dominio proprio)."""

    def setUp(self):
        p = patch('core.views._check_health_deep_cached', return_value=SAUDE_OK)
        p.start()
        self.addCleanup(p.stop)

    @override_settings(
        ALLOWED_HOSTS=['testserver', 'arosasse.tec.br', 'portfolio.busquecnpj.com.br'],
    )
    def test_raiz_mostra_o_menu_em_qualquer_host(self):
        """A raiz do menu.service e' o portfolio, em qualquer Host."""
        for host in ('testserver', 'arosasse.tec.br',
                     'portfolio.busquecnpj.com.br'):
            with self.subTest(host=host):
                resp = self.client.get('/', HTTP_HOST=host)
                self.assertEqual(resp.status_code, 200)
                self.assertTemplateUsed(resp, 'core/menu.html')
                self.assertContains(resp, 'Tecnologias usadas nos projetos')

    def test_admin_foi_removido(self):
        """O menu nao tem models nem uso do admin: /admin/ responde 404."""
        self.assertEqual(self.client.get('/admin/').status_code, 404)

    def test_raiz_nao_tem_mais_landing_comercial(self):
        """A copia comercial (ancoras, hero, 'Abrir a aplicacao') nao volta."""
        html = self.client.get(reverse('core:menu')).content.decode()
        for resto in ('class="solucao-nome"', 'Abrir a aplicação',
                      'Sistemas no ar', 'id="solucoes"', 'class="lp-hero"'):
            with self.subTest(resto=resto):
                self.assertNotIn(resto, html)

    def test_rota_site_foi_removida(self):
        """'/site/' era o preview da landing; agora responde 404 aqui."""
        self.assertEqual(self.client.get('/site/').status_code, 404)
        with self.assertRaises(NoReverseMatch):
            reverse('core:landing')

    def test_preview_do_menu_em_menu(self):
        """'/menu/' mostra o portfolio em qualquer host."""
        resp = self.client.get('/menu/')
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'core/menu.html')

    def test_canonical_do_portfolio_segue_o_dot_env(self):
        """Trocar PORTFOLIO_URL no .env muda o canonical sem mexer em codigo."""
        resp = self.client.get(reverse('core:menu'))
        self.assertContains(resp, f'<link rel="canonical" href="{PORTFOLIO_URL}/">')

    def test_portfolio_mantem_o_texto_tecnico(self):
        """Destaques tecnicos continuam no portfolio (a copia comercial saiu)."""
        html = self.client.get(reverse('core:menu')).content.decode()
        for jargao in ('keyset pagination', 'Pipeline RAG', 'pgvector'):
            with self.subTest(jargao=jargao):
                self.assertIn(jargao, html)


class HardeningTests(TestCase):
    """Configuracao de TLS/HSTS atras do nginx e admin desligado."""

    def test_proxy_ssl_header_configurado(self):
        self.assertEqual(
            settings.SECURE_PROXY_SSL_HEADER,
            ('HTTP_X_FORWARDED_PROTO', 'https'),
        )

    def test_cookies_de_sessao_e_csrf_seguem_a_mesma_flag(self):
        self.assertEqual(
            settings.SESSION_COOKIE_SECURE,
            settings.CSRF_COOKIE_SECURE,
        )
        self.assertTrue(settings.SESSION_COOKIE_HTTPONLY)

    def test_hsts_e_inteiro_nao_negativo(self):
        self.assertIsInstance(settings.SECURE_HSTS_SECONDS, int)
        self.assertGreaterEqual(settings.SECURE_HSTS_SECONDS, 0)
        self.assertIsInstance(settings.SECURE_HSTS_INCLUDE_SUBDOMAINS, bool)
        self.assertIsInstance(settings.SECURE_HSTS_PRELOAD, bool)


class HealthDeepTests(TestCase):
    """Testes reais de _check_health_deep, sem tocar na rede."""

    URL = 'https://exemplo.test/health/deep/'

    def _chamar_com_resposta(self, resposta):
        with patch('urllib.request.urlopen', return_value=resposta) as mock_open:
            resultado = views._check_health_deep(self.URL)
        return resultado, mock_open

    def test_status_ok_retorna_online(self):
        body = json.dumps({'status': 'ok'}).encode()
        resultado, mock_open = self._chamar_com_resposta(
            _RespostaFalsa(status=200, body=body)
        )
        self.assertEqual(resultado['status'], 'online')
        self.assertEqual(resultado['code'], 200)
        self.assertIsNone(resultado['erro'])
        self.assertGreaterEqual(resultado['ms'], 0)
        # GET no endpoint com o timeout configurado
        req = mock_open.call_args.args[0]
        self.assertEqual(req.get_method(), 'GET')
        self.assertEqual(req.full_url, self.URL)
        self.assertEqual(mock_open.call_args.kwargs['timeout'], HEALTH_TIMEOUT)

    def test_status_diferente_de_ok_retorna_offline(self):
        casos = [
            ({'status': 'error', 'erro': 'banco fora'}, 'banco fora'),
            ({'status': 'degradado'}, 'degradado'),
            ({'status': 'error'}, 'error'),
            ({}, 'status != ok'),
        ]
        for dados, erro_esperado in casos:
            with self.subTest(dados=dados):
                body = json.dumps(dados).encode()
                resultado, _ = self._chamar_com_resposta(
                    _RespostaFalsa(status=200, body=body)
                )
                self.assertEqual(resultado['status'], 'offline')
                self.assertEqual(resultado['code'], 200)
                self.assertEqual(resultado['erro'], erro_esperado)

    def test_json_invalido_retorna_offline(self):
        resultado, _ = self._chamar_com_resposta(
            _RespostaFalsa(status=200, body=b'isto nao e json')
        )
        self.assertEqual(resultado['status'], 'offline')
        self.assertEqual(resultado['code'], 200)
        self.assertEqual(resultado['erro'], 'JSON invalido')

    def test_http_error_retorna_offline_com_o_codigo(self):
        erro = urllib.error.HTTPError(
            self.URL, 503, 'Service Unavailable', None, None
        )
        with patch('urllib.request.urlopen', side_effect=erro):
            resultado = views._check_health_deep(self.URL)
        self.assertEqual(resultado['status'], 'offline')
        self.assertEqual(resultado['code'], 503)
        self.assertEqual(resultado['erro'], 'HTTP 503')

    def test_erros_de_rede_e_timeout_retornam_offline(self):
        erros = [
            urllib.error.URLError('sem rede'),
            socket.timeout('lento'),
            TimeoutError('lento'),
            ConnectionError('recusada'),
        ]
        for erro in erros:
            with self.subTest(erro=type(erro).__name__):
                with patch('urllib.request.urlopen', side_effect=erro):
                    resultado = views._check_health_deep(self.URL)
                self.assertEqual(resultado['status'], 'offline')
                self.assertIsNone(resultado['code'])
                self.assertTrue(resultado['erro'])
                self.assertLessEqual(len(resultado['erro']), 100)

    def test_resposta_lenta_acima_do_limiar(self):
        body = json.dumps({'status': 'ok'}).encode()
        resposta = _RespostaFalsa(status=200, body=body)
        with patch('time.monotonic', side_effect=[100.0, 103.0]), \
             patch('urllib.request.urlopen', return_value=resposta):
            resultado = views._check_health_deep(self.URL)
        self.assertEqual(resultado['status'], 'lento')
        self.assertEqual(resultado['ms'], 3000)
        self.assertIsNone(resultado['erro'])

    def test_resposta_no_limiar_e_lenta(self):
        body = json.dumps({'status': 'ok'}).encode()
        resposta = _RespostaFalsa(status=200, body=body)
        with patch('time.monotonic', side_effect=[100.0, 102.0]), \
             patch('urllib.request.urlopen', return_value=resposta):
            resultado = views._check_health_deep(self.URL)
        self.assertEqual(resultado['status'], 'lento')
        self.assertEqual(resultado['ms'], 2000)

    def test_resposta_rapida_abaixo_do_limiar_e_online(self):
        body = json.dumps({'status': 'ok'}).encode()
        resposta = _RespostaFalsa(status=200, body=body)
        with patch('time.monotonic', side_effect=[100.0, 101.999]), \
             patch('urllib.request.urlopen', return_value=resposta):
            resultado = views._check_health_deep(self.URL)
        self.assertEqual(resultado['status'], 'online')
        self.assertLess(resultado['ms'], LIMIAR_LENTO_MS)


class HealthDeepCacheTests(TestCase):
    """TTL e reaproveitamento do cache do _check_health_deep_cached."""

    URL = 'https://exemplo.test/health/deep/'

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_online_grava_no_cache_com_ttl_padrao(self):
        with patch.object(views, '_check_health_deep', return_value=SAUDE_OK), \
             patch.object(views.cache, 'get', return_value=None), \
             patch.object(views.cache, 'set') as mock_set:
            resultado = views._check_health_deep_cached(self.URL)
        self.assertEqual(resultado, SAUDE_OK)
        mock_set.assert_called_once_with(
            f'{CACHE_KEY_PREFIX}deep_{self.URL}', SAUDE_OK, CACHE_TTL
        )

    def test_offline_grava_no_cache_com_ttl_curto(self):
        offline = {'status': 'offline', 'code': None, 'ms': 1, 'erro': 'x'}
        with patch.object(views, '_check_health_deep', return_value=offline), \
             patch.object(views.cache, 'get', return_value=None), \
             patch.object(views.cache, 'set') as mock_set:
            resultado = views._check_health_deep_cached(self.URL)
        self.assertEqual(resultado, offline)
        mock_set.assert_called_once_with(
            f'{CACHE_KEY_PREFIX}deep_{self.URL}', offline, CACHE_TTL_OFFLINE
        )

    def test_cache_hit_nao_chama_o_check(self):
        with patch.object(views, '_check_health_deep') as mock_check, \
             patch.object(views.cache, 'get', return_value=SAUDE_OK):
            resultado = views._check_health_deep_cached(self.URL)
        self.assertEqual(resultado, SAUDE_OK)
        mock_check.assert_not_called()

    def test_segunda_chamada_usa_o_resultado_do_cache(self):
        with patch.object(views, '_check_health_deep', return_value=SAUDE_OK) as mock_check:
            primeiro = views._check_health_deep_cached(self.URL)
            segundo = views._check_health_deep_cached(self.URL)
        self.assertEqual(primeiro, SAUDE_OK)
        self.assertEqual(segundo, SAUDE_OK)
        self.assertEqual(mock_check.call_count, 1)


class BarraComumTests(TestCase):
    """A barra core/_topbar.html e identica no menu e no detalhe.

    Ela traz os mesmos 4 apps do menu do cnpj_interface (Empresas,
    Proximidade, Estatisticas, Chat IA) + Entrar + Inicio (que agora aponta
    para a landing do cnpj_interface em /site/).
    """

    def setUp(self):
        p = patch('core.views._check_health_deep_cached', return_value=SAUDE_OK)
        p.start()
        self.addCleanup(p.stop)

    def test_menu_e_detalhe_usam_a_mesma_barra(self):
        for url in (reverse('core:menu'),
                    reverse('core:detalhe_projeto', args=['cnpj'])):
            with self.subTest(url=url):
                resp = self.client.get(url)
                self.assertEqual(resp.status_code, 200)
                self.assertTemplateUsed(resp, 'core/_topbar.html')
                self.assertContains(resp, 'id="siteTema"')
                self.assertContains(resp, 'js/tema.js')

    def test_tema_usa_a_chave_unica_e_le_a_antiga(self):
        """'sistema-tema' e' a chave do sistema; 'menu-theme' so como fallback."""
        for url in (reverse('core:menu'),
                    reverse('core:detalhe_projeto', args=['cnpj'])):
            with self.subTest(url=url):
                html = self.client.get(url).content.decode()
                self.assertIn('sistema-tema', html)
                self.assertIn('menu-theme', html)
                self.assertIn('data-bs-theme', html)
                self.assertIn('css/site.css', html)

    @override_settings(DEBUG=True)
    def test_inicio_do_portfolio_aponta_para_a_landing_do_cnpj(self):
        """O Inicio do portfolio leva ao /site/ do cnpj (dev: porta 8002)."""
        resp = self.client.get(reverse('core:menu'))
        self.assertTrue(resp.context['landing_url'].endswith(':8002/'))
        self.assertIn(f'href="{resp.context["landing_url"]}"', resp.content.decode())

    def test_landing_url_do_env_vence_o_padrao(self):
        """LANDING_URL no .env muda o destino do Inicio sem mexer em codigo."""
        with patch('core.views.LANDING_URL', 'https://exemplo.test/site/'):
            resp = self.client.get(reverse('core:menu'))
        self.assertEqual(resp.context['landing_url'], 'https://exemplo.test/site/')
