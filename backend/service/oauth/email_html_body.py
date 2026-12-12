def get_html_data(verify_num: int):
    body_data = f"""
            <!DOCTYPE html>
            <html lang="ko">
            <head>
                <meta charset="UTF-8">
            </head>
            <body style="margin: 0; padding: 0; background-color: #f4f4f4; font-family: 'Apple SD Gothic Neo', 'Noto Sans KR', sans-serif;">
                <div style="max-width: 100%; padding: 40px 0; background-color: #f4f4f4;">
                    <table border="0" cellpadding="0" cellspacing="0" style="margin: 0 auto; background-color: #ffffff; width: 500px; border-radius: 12px; overflow: hidden; box-shadow: 0 4px 15px rgba(0,0,0,0.05);">
    
                        <tr>
                            <td style="padding: 30px 40px; background-color: #222222; text-align: center;">
                                <h1 style="color: #ffffff; margin: 0; font-size: 22px; letter-spacing: 1px;">SHOW-GY</h1>
                            </td>
                        </tr>
    
                        <tr>
                            <td style="padding: 40px 40px 30px 40px;">
                                <h2 style="margin: 0 0 20px 0; font-size: 20px; color: #333333;">이메일 인증번호</h2>
                                <p style="margin: 0 0 30px 0; font-size: 14px; line-height: 1.6; color: #666666;">
                                    안녕하세요. SHOW-GY 서비스를 이용해 주셔서 감사합니다.<br>
                                    아래 인증번호를 입력하여 본인 인증을 완료해 주세요.
                                </p>
    
                                <div style="background-color: #f8f9fa; border: 2px dashed #e9ecef; border-radius: 8px; padding: 20px; text-align: center; margin-bottom: 30px;">
                                    <span style="font-size: 32px; font-weight: bold; letter-spacing: 4px; color: #007bff;">{verify_num}</span>
                                </div>
    
                                <p style="margin: 0; font-size: 13px; color: #999999; text-align: center;">
                                    이 코드는 <strong>5분</strong> 동안만 유효합니다.<br>
                                    본인이 요청하지 않았다면 이 메일을 무시하셔도 됩니다.
                                </p>
                            </td>
                        </tr>
    
                        <tr>
                            <td style="padding: 20px; background-color: #f8f9fa; text-align: center; border-top: 1px solid #eeeeee;">
                                <p style="margin: 0; font-size: 11px; color: #aaaaaa;">
                                    © SHOW-GY. All rights reserved.
                                </p>
                            </td>
                        </tr>
                    </table>
                </div>
            </body>
            </html>
            """
    return body_data