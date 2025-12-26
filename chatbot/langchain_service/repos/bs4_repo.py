from bs4 import BeautifulSoup

def get_title(soup):
    if soup.find('title') : return soup.find('title').get_text()
    return "에러 처리 코드"

def get_paragraphs(soup):
    paragraphs = [p.get_text() for p in soup.find_all('p')[:10]]
    return paragraphs

def get_beautiful_soup_object(text, features = 'html.parser'):
    return BeautifulSoup(text, features)