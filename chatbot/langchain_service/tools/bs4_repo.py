import requests

from bs4 import BeautifulSoup

from schemas.schema import CrawlingData, CrawlingDataList

def get_url_content_by_soup(link_list, timeout)->CrawlingDataList:
    crawling_data_list = []

    for idx in range(len(link_list)):
        response = requests.get(link_list[idx], timeout = timeout)
        soup = BeautifulSoup(response.text, 'html.parser')

        title = soup.find('title').get_text() if soup.find('title') else ''
        paragraphs = [p.get_text() for p in soup.find_all('p')[:10]]
        content = '\n'.join(paragraphs)

        crawling_data = CrawlingData(
            title = title,
            paragraphs = paragraphs,
            content = content
        )

        crawling_data_list.append(crawling_data)

    return CrawlingDataList(
        DataList = crawling_data_list
    )