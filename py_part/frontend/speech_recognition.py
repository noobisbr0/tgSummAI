import os
import logging
import asyncio
import tempfile
from pydub import AudioSegment
from faster_whisper import WhisperModel

class SpeechRecognizer:
    def __init__(self, model_size="base"):
        """
        Инициализация распознавателя речи на основе faster-whisper
        
        Args:
            model_size (str): Размер модели Whisper ('tiny', 'base', 'small', 'medium', 'large')
        """
        self.model_size = model_size
        self.model = None  # Ленивая инициализация модели
    
    async def transcribe_voice(self, voice_file_path):
        """
        Асинхронное распознавание речи из голосового сообщения
        
        Args:
            voice_file_path (str): Путь к файлу голосового сообщения
        
        Returns:
            str: Распознанный текст или сообщение об ошибке
        """
        try:
            # Конвертация аудио в WAV формат для лучшего распознавания
            wav_file_path = await self._convert_to_wav(voice_file_path)
            
            # Распознавание речи в отдельном потоке
            loop = asyncio.get_event_loop()
            transcript = await loop.run_in_executor(
                None,
                lambda: self._transcribe_sync(wav_file_path)
            )
            
            # Удаление временного WAV файла
            if os.path.exists(wav_file_path) and wav_file_path != voice_file_path:
                os.remove(wav_file_path)
            
            return transcript
        
        except Exception as e:
            logging.error(f"Ошибка при распознавании речи: {e}")
            return "Не удалось распознать речь. Пожалуйста, попробуйте еще раз."
    
    async def _convert_to_wav(self, audio_file_path):
        """
        Конвертация аудиофайла в формат WAV
        
        Args:
            audio_file_path (str): Путь к исходному аудиофайлу
        
        Returns:
            str: Путь к WAV файлу
        """
        try:
            # Создание временного файла
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as temp_file:
                wav_file_path = temp_file.name
            
            # Конвертация аудио в отдельном потоке
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: self._convert_audio_sync(audio_file_path, wav_file_path)
            )
            
            return wav_file_path
        
        except Exception as e:
            logging.error(f"Ошибка при конвертации аудио: {e}")
            return audio_file_path  # Возвращаем исходный файл в случае ошибки
    
    def _convert_audio_sync(self, input_path, output_path):
        """
        Синхронная конвертация аудио в WAV формат
        
        Args:
            input_path (str): Путь к исходному аудиофайлу
            output_path (str): Путь для сохранения WAV файла
        """
        try:
            # Определение формата по расширению файла
            file_ext = os.path.splitext(input_path)[1].lower()
            
            if file_ext == '.ogg':
                audio = AudioSegment.from_ogg(input_path)
            elif file_ext == '.mp3':
                audio = AudioSegment.from_mp3(input_path)
            elif file_ext == '.wav':
                audio = AudioSegment.from_wav(input_path)
            else:
                # Для других форматов пробуем автоопределение
                audio = AudioSegment.from_file(input_path)
            
            # Конвертация в WAV
            audio = audio.set_channels(1)  # Моно для лучшего распознавания
            audio = audio.set_frame_rate(16000)  # 16 кГц для Whisper
            audio.export(output_path, format="wav")
            
        except Exception as e:
            logging.error(f"Ошибка при конвертации аудио: {e}")
            raise
    
    def _transcribe_sync(self, audio_file_path):
        """
        Синхронное распознавание речи
        
        Args:
            audio_file_path (str): Путь к аудиофайлу
        
        Returns:
            str: Распознанный текст
        """
        try:
            # Ленивая инициализация модели при первом использовании
            if self.model is None:
                logging.info(f"Инициализация модели Whisper ({self.model_size})...")
                self.model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
            
            # Распознавание речи
            segments, info = self.model.transcribe(audio_file_path, language="ru")
            
            # Сборка результата
            transcript = " ".join([segment.text for segment in segments])
            
            if not transcript:
                return "Не удалось распознать речь. Пожалуйста, попробуйте еще раз."
            
            return transcript.strip()
            
        except Exception as e:
            logging.error(f"Ошибка при распознавании речи: {e}")
            return "Произошла ошибка при распознавании речи."
