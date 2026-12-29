// PC implementation of the PS4 hardware JPEG decoder plugin ("PS4JpegDec"), used for the phones'
// portraits, drawings and photos. It keeps the surface the game uses; Unity does the decoding.
// Output rows are top to bottom, as on the PS4.
//
// These methods are called from JpegDecode's worker thread.

using System;
using System.Runtime.InteropServices;
using UnityEngine;

public class PS4JpegDec
{
    // Field order and types are kept so Marshal.SizeOf / StructureToPtr /
    // PtrToStructure on these structs behave as the caller expects.
    public struct SceJpegDecCreateParam
    {
        public uint thisSize;
        public uint attribute;
        public uint maxImageWidth;
    }

    public struct SceJpegDecDecodeParam
    {
        public IntPtr jpegMemAddr;
        public IntPtr imageMemAddr;
        public IntPtr coefficientMemAddr;
        public uint jpegMemSize;
        public uint imageMemSize;
        public uint coefficientMemSize;
        public ushort decodeMode;
        public ushort downScale;
        public ushort pixelFormat;
        public ushort alphaValue;
        public uint imagePitch;
    }

    public struct SceJpegDecImageInfo
    {
        public uint imageWidth;
        public uint imageHeight;
        public ushort colorSpace;
        public ushort componentNumber;
        public byte componentId_0;
        public byte componentId_1;
        public byte componentId_2;
        public byte componentId_3;
        public byte samplingFactor_0;
        public byte samplingFactor_1;
        public byte samplingFactor_2;
        public byte samplingFactor_3;
        public uint coefficientMemSize;
        public uint suitableCscAttribute;
        public uint outputImageWidth;
        public uint outputImageHeight;
    }

    public struct SceJpegDecParseParam
    {
        public IntPtr jpegMemAddr;
        public uint jpegMemSize;
        public ushort decodeMode;
        public ushort downScale;
    }

    public enum SceJpegDecAttribute
    {
        SCE_JPEG_DEC_ATTRIBUTE_CSC_STD_SAMPLING = 1,
        SCE_JPEG_DEC_ATTRIBUTE_CSC_FULL_SAMPLING = 2
    }

    public enum SceJpegDecDecodeMode
    {
        SCE_JPEG_DEC_DECODE_MODE_NORMAL = 0,
        SCE_JPEG_DEC_DECODE_MODE_MJPEG = 1
    }

    public enum SceJpegDecColorSpace
    {
        SCE_JPEG_DEC_COLOR_SPACE_UNKNOWN = 0,
        SCE_JPEG_DEC_COLOR_SPACE_YCC = 1,
        SCE_JPEG_DEC_COLOR_SPACE_GRAYSCALE = 2
    }

    public enum SceJpegDecPixelFormat
    {
        SCE_JPEG_DEC_PIXEL_FORMAT_R8G8B8A8 = 0,
        SCE_JPEG_DEC_PIXEL_FORMAT_B8G8R8A8 = 1,
        SCE_JPEG_DEC_PIXEL_FORMAT_Y8U8Y8V8 = 10,
        SCE_JPEG_DEC_PIXEL_FORMAT_Y8 = 11
    }

    // Negative result for data that is not a readable JPEG.
    private const int ErrorBadData = unchecked((int)0x80650101);

    private const int WorkMemorySize = 64;
    private static readonly IntPtr DummyHandle = new IntPtr(1);

    public static int LoadModule()
    {
        return 0;
    }

    public static int UnloadModule()
    {
        return 0;
    }

    public static int QueryMemorySize(IntPtr param)
    {
        return WorkMemorySize;
    }

    public static int Create(IntPtr param, IntPtr memoryAddress, uint memorySize, ref IntPtr handle)
    {
        handle = DummyHandle;
        return 0;
    }

    public static int Delete(IntPtr handle)
    {
        return 0;
    }

    public static int ParseHeader(IntPtr param, IntPtr imageInfo, byte[] jpegMemAddr, uint jpegMemSize)
    {
        var info = default(SceJpegDecImageInfo);
        int result = ErrorBadData;
        int i = 2;
        int size = (int)Math.Min(jpegMemSize, (uint)jpegMemAddr.Length);
        while (size > 4 && jpegMemAddr[0] == 0xFF && jpegMemAddr[1] == 0xD8 && i + 9 < size && jpegMemAddr[i] == 0xFF)
        {
            byte marker = jpegMemAddr[i + 1];
            if (marker == 0xFF)
            {
                i++;
                continue;
            }
            if (marker >= 0xC0 && marker <= 0xC2)
            {
                info.imageHeight = info.outputImageHeight = (uint)((jpegMemAddr[i + 5] << 8) | jpegMemAddr[i + 6]);
                info.imageWidth = info.outputImageWidth = (uint)((jpegMemAddr[i + 7] << 8) | jpegMemAddr[i + 8]);
                info.coefficientMemSize = WorkMemorySize;
                result = 0;
                break;
            }
            i += 2 + ((jpegMemAddr[i + 2] << 8) | jpegMemAddr[i + 3]);
        }
        Marshal.StructureToPtr(info, imageInfo, false);
        return result;
    }

    public static int Decode(IntPtr handle, IntPtr param, IntPtr imageInfo, byte[] jpegMemAddr, uint jpegMemSize, byte[] imageMemAddr, uint imageMemSize)
    {
        var data = new byte[jpegMemSize];
        Array.Copy(jpegMemAddr, data, data.Length);
        bool bgra = ((SceJpegDecDecodeParam)Marshal.PtrToStructure(param, typeof(SceJpegDecDecodeParam))).pixelFormat
            == (ushort)SceJpegDecPixelFormat.SCE_JPEG_DEC_PIXEL_FORMAT_B8G8R8A8;
        int result = ErrorBadData;
        PortJpegMainThread.Run(() =>
        {
            var texture = new Texture2D(2, 2, TextureFormat.RGBA32, false);
            bool loaded = texture.LoadImage(data, false);
            if (!loaded)
                Debug.LogWarning("[PortJpeg] Texture2D.LoadImage failed: " + data.Length + " bytes");
            if (loaded && (long)texture.width * texture.height * 4 <= imageMemAddr.Length)
            {
                Color32[] pixels = texture.GetPixels32();
                int width = texture.width, height = texture.height, at = 0;
                for (int y = height - 1; y >= 0; y--)
                    for (int x = 0; x < width; x++)
                    {
                        Color32 c = pixels[y * width + x];
                        imageMemAddr[at++] = bgra ? c.b : c.r;
                        imageMemAddr[at++] = c.g;
                        imageMemAddr[at++] = bgra ? c.r : c.b;
                        imageMemAddr[at++] = c.a;
                    }
                result = 0;
            }
            UnityEngine.Object.Destroy(texture);
        });
        return result;
    }
}
