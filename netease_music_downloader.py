import requests
import os
import re
import json
import subprocess
import tempfile
import shutil
from urllib.parse import quote


class NeteaseMusicDownloader:
    def __init__(self):
        self.session = requests.Session()
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
            'Referer': 'https://music.163.com/'
        }
        self.session.headers.update(self.headers)
        self.download_dir = self.get_default_download_dir()
        self.ensure_download_dir()

    def get_default_download_dir(self):
        return r'E:\OneDrive\AI_Trae_projects\网易云音乐下载\downloads'

    def ensure_download_dir(self):
        if not os.path.exists(self.download_dir):
            os.makedirs(self.download_dir)

    def set_download_dir(self, path):
        if path:
            self.download_dir = os.path.abspath(path)
            self.ensure_download_dir()

    def check_ffmpeg(self):
        try:
            subprocess.run(['ffmpeg', '-version'], capture_output=True, check=True)
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            print('警告: 未找到ffmpeg，无法进行音频格式转换！')
            print('请安装ffmpeg并添加到系统PATH中')
            print('下载地址: https://ffmpeg.org/download.html')
            return False

    def get_lyric(self, song_id):
        url = f'https://music.163.com/api/song/lyric?id={song_id}&lv=1&kv=1&tv=-1'
        try:
            response = self.session.get(url)
            if response.status_code == 200:
                data = response.json()
                if data.get('code') == 200:
                    lrc = data.get('lrc', {})
                    if lrc:
                        return lrc.get('lyric', '')
            return ''
        except Exception as e:
            print(f'获取歌词失败: {e}')
            return ''

    def download_cover(self, cover_url, save_path):
        try:
            response = self.session.get(cover_url, timeout=30)
            if response.status_code == 200:
                with open(save_path, 'wb') as f:
                    f.write(response.content)
                return True
            return False
        except Exception as e:
            print(f'下载封面失败: {e}')
            return False

    def convert_to_flac_with_metadata(self, input_path, output_path, song_info, temp_dir):
        try:
            song_name = song_info.get('name', '')
            artists = '/'.join([ar.get('name', '') for ar in song_info.get('ar', [])])
            album_name = song_info.get('al', {}).get('name', '')
            cover_url = song_info.get('al', {}).get('picUrl', '')
            song_id = song_info.get('id', '')
            
            cover_path = None
            if cover_url:
                cover_path = os.path.join(temp_dir, 'cover.jpg')
                if not self.download_cover(cover_url, cover_path):
                    cover_path = None
            
            lyric = ''
            if song_id:
                lyric = self.get_lyric(song_id)
            
            if lyric:
                print(f'  已获取歌词')

            cmd = ['ffmpeg', '-i', input_path]
            
            if cover_path and os.path.exists(cover_path):
                cmd.extend(['-i', cover_path])

            cmd.extend([
                '-c:a', 'flac',
                '-compression_level', '8',
                '-map', '0:a'
            ])

            if cover_path and os.path.exists(cover_path):
                cmd.extend(['-map', '1:v', '-c:v', 'mjpeg', '-disposition:v', 'attached_pic'])

            if song_name:
                cmd.extend(['-metadata', f'title={song_name}'])
            if artists:
                cmd.extend(['-metadata', f'artist={artists}'])
            if album_name:
                cmd.extend(['-metadata', f'album={album_name}'])
            if lyric:
                cmd.extend(['-metadata', f'LYRICS={lyric}'])

            cmd.extend([
                '-y',
                '-hide_banner',
                '-loglevel', 'error',
                output_path
            ])

            print(f'  直接输出到: {output_path}')

            result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='ignore')
            
            if result.returncode == 0 and os.path.exists(output_path):
                print(f'  转换成功，文件大小: {os.path.getsize(output_path)} 字节')
                print(f'  文件保存成功: {output_path}')
                if lyric:
                    print(f'  歌词已嵌入FLAC文件')
                
                return True
            else:
                print(f'转换失败: {result.stderr}')
                return False
        except Exception as e:
            print(f'转换出错: {e}')
            import traceback
            traceback.print_exc()
            return False

    def search_artist(self, keyword):
        url = f'https://music.163.com/api/cloudsearch/pc?s={quote(keyword)}&type=100'
        try:
            response = self.session.get(url)
            if response.status_code == 200:
                data = response.json()
                if data.get('code') == 200:
                    artists = data.get('result', {}).get('artists', [])
                    return artists
            return []
        except Exception as e:
            print(f'搜索失败: {e}')
            return []

    def select_artist_from_search(self, artists):
        if not artists:
            return None

        print(f'\n搜索到 {len(artists)} 位艺术家:')
        print('=' * 80)
        print(f'{"序号":<6}{"艺术家名称":<30}{"歌曲数":<10}')
        print('-' * 80)

        for idx, artist in enumerate(artists[:10], 1):
            name = artist.get('name', 'Unknown')
            song_count = artist.get('albumSize', 0)
            name_display = name[:28] + '..' if len(name) > 28 else name
            print(f'{idx:<6}{name_display:<30}{song_count:<10}')
        print('=' * 80)

        while True:
            choice = input('\n请选择艺术家序号 (输入 0 返回): ').strip()
            if choice == '0':
                return None
            try:
                idx = int(choice) - 1
                if 0 <= idx < min(len(artists), 10):
                    return {'type': 'artist', 'id': str(artists[idx]['id'])}
                else:
                    print('请输入有效的序号!')
            except:
                print('请输入有效的数字!')

    def parse_url(self, url):
        url = url.strip()
        if not url:
            return None

        patterns = {
            'artist': r'artist\?id=(\d+)',
            'album': r'album\?id=(\d+)',
            'playlist': r'playlist\?id=(\d+)',
            'song': r'song\?id=(\d+)'
        }

        for type_name, pattern in patterns.items():
            match = re.search(pattern, url)
            if match:
                return {'type': type_name, 'id': match.group(1)}

        if url.isdigit():
            return {'type': 'artist', 'id': url}

        return None

    def get_artist_songs(self, artist_id):
        url = f'https://music.163.com/api/artist/top/song?id={artist_id}'
        try:
            response = self.session.get(url)
            if response.status_code == 200:
                data = response.json()
                if data.get('code') == 200:
                    songs = data.get('songs', [])
                    return songs
            return []
        except Exception as e:
            print(f'获取艺术家歌曲列表失败: {e}')
            return []

    def get_album_songs(self, album_id):
        url = f'https://music.163.com/api/album?id={album_id}'
        try:
            response = self.session.get(url)
            if response.status_code == 200:
                data = response.json()
                if data.get('code') == 200:
                    album = data.get('album', {})
                    
                    songs = album.get('songs', [])
                    if songs:
                        return songs
                    
                    track_ids = album.get('trackIds', [])
                    if track_ids:
                        ids = [t.get('id') for t in track_ids]
                        return self.get_songs_detail_batch(ids)
                    
                    return songs
            return []
        except Exception as e:
            print(f'获取专辑歌曲列表失败: {e}')
            import traceback
            traceback.print_exc()
            return []

    def get_song_detail(self, song_id):
        url = f'https://music.163.com/api/song/detail?ids=[{song_id}]'
        try:
            response = self.session.get(url)
            if response.status_code == 200:
                data = response.json()
                if data.get('code') == 200:
                    songs = data.get('songs', [])
                    return songs[0] if songs else None
            return None
        except Exception as e:
            print(f'获取歌曲详情失败: {e}')
            return None

    def get_songs_detail_batch(self, song_ids):
        if not song_ids:
            return []
        
        all_songs = []
        batch_size = 20
        
        for i in range(0, len(song_ids), batch_size):
            batch_ids = song_ids[i:i+batch_size]
            ids_str = ','.join([str(id) for id in batch_ids])
            url = f'https://music.163.com/api/song/detail?ids=[{ids_str}]'
            try:
                response = self.session.get(url)
                if response.status_code == 200:
                    data = response.json()
                    if data.get('code') == 200:
                        songs = data.get('songs', [])
                        all_songs.extend(songs)
            except Exception as e:
                print(f'批量获取歌曲详情失败: {e}')
        
        return all_songs

    def get_playlist_songs(self, playlist_id):
        url = f'https://music.163.com/api/v6/playlist/detail?id={playlist_id}'
        try:
            response = self.session.get(url)
            if response.status_code == 200:
                data = response.json()
                if data.get('code') == 200:
                    playlist = data.get('playlist', {})
                    track_ids = playlist.get('trackIds', [])
                    
                    if track_ids:
                        ids = [t.get('id') for t in track_ids]
                        songs = self.get_songs_detail_batch(ids)
                        return songs
                    
                    tracks = playlist.get('tracks', [])
                    return tracks
            return []
        except Exception as e:
            print(f'获取歌单歌曲列表失败: {e}')
            return []

    def get_songs_by_type(self, resource_type, resource_id):
        if resource_type == 'artist':
            songs = self.get_artist_songs(resource_id)
            return songs
        elif resource_type == 'playlist':
            songs = self.get_playlist_songs(resource_id)
            return songs
        elif resource_type == 'album':
            songs = self.get_album_songs(resource_id)
            return songs
        elif resource_type == 'song':
            song = self.get_song_detail(resource_id)
            return [song] if song else []
        return []

    def display_songs(self, songs):
        if not songs:
            print('没有找到歌曲')
            return []

        print(f'\n共找到 {len(songs)} 首歌曲:')
        print('=' * 80)
        print(f'{"序号":<6}{"歌曲名称":<30}{"艺术家":<20}{"时长":<10}')
        print('-' * 80)

        for idx, song in enumerate(songs, 1):
            song_name = song.get('name', 'Unknown')
            artists = '/'.join([ar.get('name', 'Unknown') for ar in song.get('ar', [])])
            duration = song.get('dt', 0) // 1000
            minutes, seconds = divmod(duration, 60)
            duration_str = f'{minutes}:{seconds:02d}'

            song_name_display = song_name[:28] + '..' if len(song_name) > 28 else song_name
            artists_display = artists[:18] + '..' if len(artists) > 18 else artists

            print(f'{idx:<6}{song_name_display:<30}{artists_display:<20}{duration_str:<10}')
        print('=' * 80)

        return songs

    def select_songs(self, songs):
        if not songs:
            return []

        print('\n请选择要下载的歌曲:')
        print('  - 输入 "all" 或 "a" 下载所有歌曲')
        print('  - 输入单个序号 (如: 5) 下载单首歌曲')
        print('  - 输入多个序号用逗号分隔 (如: 1,3,5) 下载多首歌曲')
        print('  - 输入范围 (如: 1-10) 下载范围歌曲')
        print('  - 混合使用 (如: 1,3-5,7)')
        print('  - 输入 "q" 取消并返回')

        while True:
            choice = input('\n请输入你的选择: ').strip()

            if not choice:
                print('请输入有效的选择!')
                continue

            if choice.lower() == 'q':
                print('已取消选择')
                return None

            if choice.lower() in ['all', 'a']:
                return songs

            selected_indices = []
            try:
                parts = choice.split(',')
                for part in parts:
                    part = part.strip()
                    if '-' in part:
                        start, end = map(int, part.split('-'))
                        selected_indices.extend(range(start - 1, end))
                    else:
                        selected_indices.append(int(part) - 1)

                selected_indices = sorted(list(set(selected_indices)))
                selected_indices = [i for i in selected_indices if 0 <= i < len(songs)]

                if not selected_indices:
                    print('没有有效的选择，请重试!')
                    continue

                selected_songs = [songs[i] for i in selected_indices]
                print(f'\n已选择 {len(selected_songs)} 首歌曲')
                return selected_songs

            except Exception as e:
                print(f'输入错误: {e}，请重试!')

    def download_song_internal(self, song_id, temp_path, ext='flac'):
        url = f'https://music.163.com/song/media/outer/url?id={song_id}.{ext}'
        try:
            response = self.session.get(url, stream=True, timeout=30, allow_redirects=True)
            if response.status_code == 200:
                content_type = response.headers.get('content-type', '')
                if 'audio' in content_type or 'octet-stream' in content_type:
                    total_size = int(response.headers.get('content-length', 0))
                    downloaded_size = 0

                    with open(temp_path, 'wb') as f:
                        for chunk in response.iter_content(chunk_size=8192):
                            if chunk:
                                f.write(chunk)
                                downloaded_size += len(chunk)

                    if os.path.getsize(temp_path) > 1024:
                        return True
                    else:
                        if os.path.exists(temp_path):
                            os.remove(temp_path)
            return False
        except Exception as e:
            if os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except:
                    pass
            return False

    def download_song(self, song_info):
        song_id = song_info['id']
        song_name = song_info['name']
        artists = '/'.join([ar.get('name', 'Unknown') for ar in song_info.get('ar', [])])
        
        filename = f'{artists} - {song_name}.flac'
        filename = re.sub(r'[\\/:*?"<>|]', '_', filename)
        final_path = os.path.join(self.download_dir, filename)

        if os.path.exists(final_path):
            print(f'文件已存在，跳过: {filename}')
            return True

        temp_dir = tempfile.mkdtemp()
        temp_flac = os.path.join(temp_dir, 'temp.flac')
        temp_mp3 = os.path.join(temp_dir, 'temp.mp3')

        try:
            print(f'正在尝试下载FLAC版本...')
            print(f'  最终目标路径: {final_path}')
            if self.download_song_internal(song_id, temp_flac, 'flac'):
                if self.check_ffmpeg():
                    print('正在添加封面和歌词...')
                    if self.convert_to_flac_with_metadata(temp_flac, final_path, song_info, temp_dir):
                        print(f'下载完成 (FLAC + 封面 + 歌词): {filename}')
                        print(f'  确认文件存在: {os.path.exists(final_path)}')
                        if os.path.exists(final_path):
                            print(f'  文件大小: {os.path.getsize(final_path)} 字节')
                        return True
                import shutil
                shutil.copy2(temp_flac, final_path)
                print(f'下载完成 (FLAC): {filename}')
                print(f'  确认文件存在: {os.path.exists(final_path)}')
                if os.path.exists(final_path):
                    print(f'  文件大小: {os.path.getsize(final_path)} 字节')
                return True

            print(f'FLAC版本不存在，下载MP3版本并转换为FLAC...')
            print(f'  最终目标路径: {final_path}')
            if self.download_song_internal(song_id, temp_mp3, 'mp3'):
                if not self.check_ffmpeg():
                    print('无法进行格式转换，请安装ffmpeg')
                    return False

                print('正在转换为FLAC格式并添加封面和歌词...')
                if self.convert_to_flac_with_metadata(temp_mp3, final_path, song_info, temp_dir):
                    print(f'转换完成 (FLAC + 封面 + 歌词): {filename}')
                    print(f'  确认文件存在: {os.path.exists(final_path)}')
                    if os.path.exists(final_path):
                        print(f'  文件大小: {os.path.getsize(final_path)} 字节')
                    return True
                else:
                    if os.path.exists(final_path):
                        os.remove(final_path)
                    return False

            print(f'下载失败: {song_name} - 无法获取音频文件')
            return False

        finally:
            try:
                if os.path.exists(temp_flac):
                    os.remove(temp_flac)
                if os.path.exists(temp_mp3):
                    os.remove(temp_mp3)
                temp_final = os.path.join(temp_dir, 'temp_final.flac')
                if os.path.exists(temp_final):
                    os.remove(temp_final)
                cover_path = os.path.join(temp_dir, 'cover.jpg')
                if os.path.exists(cover_path):
                    os.remove(cover_path)
                os.rmdir(temp_dir)
            except:
                pass

    def download_selected_songs(self, songs):
        if not songs:
            print('没有歌曲需要下载')
            return

        success_count = 0
        total = len(songs)

        for i, song in enumerate(songs, 1):
            print(f'\n[{i}/{total}] 正在处理: {song.get("name", "Unknown")}')
            if self.download_song(song):
                success_count += 1

        print(f'\n全部完成！成功处理 {success_count}/{total} 首歌曲')
        print(f'歌曲保存在: {os.path.abspath(self.download_dir)}')

    def select_download_dir(self):
        print(f'\n当前保存目录: {self.download_dir}')
        choice = input('是否修改保存目录? (y/n, 默认n): ').strip().lower()
        if choice in ['y', 'yes']:
            while True:
                new_path = input('请输入新的保存目录路径: ').strip()
                if new_path:
                    try:
                        self.set_download_dir(new_path)
                        print(f'保存目录已设置为: {self.download_dir}')
                        break
                    except Exception as e:
                        print(f'无效的路径: {e}，请重试!')
                else:
                    print('请输入有效的路径!')

    def run(self):
        print('=' * 80)
        print('              网易云音乐下载器 (FLAC专用版)')
        print('=' * 80)
        print('\n功能说明:')
        print('  - 优先下载FLAC无损格式')
        print('  - 若无FLAC版本，自动下载MP3并转换为FLAC')
        print('  - 所有输出均为FLAC格式')
        print('  - 支持歌词和封面嵌入')
        print('\n支持以下输入方式:')
        print('  - 完整链接: https://music.163.com/#/playlist?id=12345678')
        print('  - 歌单/专辑/单曲ID: 12345678')
        print('  - 艺术家名称: 漫游会议室')
        print('=' * 80)

        self.select_download_dir()

        while True:
            user_input = input('\n请输入链接/ID/艺术家名称 (输入 q 退出): ').strip()

            if user_input.lower() == 'q':
                print('再见!')
                break

            if not user_input:
                continue

            # 尝试解析URL或ID
            resource = self.parse_url(user_input)
            if resource:
                print(f'\n已识别: {resource["type"]} (ID: {resource["id"]})')
            else:
                # 尝试作为艺术家名称搜索
                print('正在搜索艺术家...')
                artists = self.search_artist(user_input)
                if not artists:
                    print('未找到相关艺术家，请重新输入!')
                    continue
                
                resource = self.select_artist_from_search(artists)
                if not resource:
                    continue

                print(f'\n已选择: 艺术家 (ID: {resource["id"]})')

            print('正在获取歌曲列表...')
            songs = self.get_songs_by_type(resource['type'], resource['id'])

            if not songs:
                print('未找到任何歌曲')
                continue

            songs = self.display_songs(songs)

            selected_songs = self.select_songs(songs)
            
            if selected_songs is None:
                continue

            confirm = input(f'\n确认下载 {len(selected_songs)} 首歌曲 (FLAC格式)? (y/n, 默认y): ').strip().lower()
            if confirm not in ['n', 'no']:
                self.download_selected_songs(selected_songs)
            else:
                print('已取消下载')

            another = input('\n是否继续下载其他音乐? (y/n, 默认y): ').strip().lower()
            if another in ['n', 'no']:
                print('再见!')
                break


if __name__ == '__main__':
    downloader = NeteaseMusicDownloader()
    downloader.run()
