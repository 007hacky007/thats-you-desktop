// PC implementation of the PS4 hardware JPEG encoder plugin ("PS4JpegEnc"), used for the player
// thumbnails. Input rows are top to bottom, as on the PS4; Encode returns the JPEG's size.
//
// These methods are called from JpegEncode's worker thread; EncodeArrayToJPG is thread safe.

using System;
using System.Runtime.InteropServices;
using UnityEngine;
using UnityEngine.Experimental.Rendering;

public class PS4JpegEnc
{
    public enum SceJpegEncEncodeMode
    {
        SCE_JPEG_ENC_ENCODE_MODE_NORMAL = 0,
        SCE_JPEG_ENC_ENCODE_MODE_MJPEG = 1
    }

    public enum SceJpegEncColorSpace
    {
        SCE_JPEG_ENC_COLOR_SPACE_YCC = 1,
        SCE_JPEG_ENC_COLOR_SPACE_GRAYSCALE = 2
    }

    public enum SceJpegEncSamplingType
    {
        SCE_JPEG_ENC_SAMPLING_TYPE_FULL = 0,
        SCE_JPEG_ENC_SAMPLING_TYPE_422 = 1,
        SCE_JPEG_ENC_SAMPLING_TYPE_420 = 2
    }

    public enum SceJpegEncPixelFormat
    {
        SCE_JPEG_ENC_PIXEL_FORMAT_R8G8B8A8 = 0,
        SCE_JPEG_ENC_PIXEL_FORMAT_B8G8R8A8 = 1,
        SCE_JPEG_ENC_PIXEL_FORMAT_Y8U8Y8V8 = 10,
        SCE_JPEG_ENC_PIXEL_FORMAT_Y8 = 11
    }

    // Field order and types are kept so Marshal.SizeOf / StructureToPtr on
    // these structs behave as the caller expects.
    public struct SceJpegEncCreateParam
    {
        public uint thisSize;
        public uint attribute;
    }

    public struct SceJpegEncEncodeParam
    {
        public IntPtr imageMemAddr;
        public IntPtr jpegMemAddr;
        public uint imageMemSize;
        public uint jpegMemSize;
        public uint imageWidth;
        public uint imageHeight;
        public uint imagePitch;
        public ushort pixelFormat;
        public ushort encodeMode;
        public ushort colorSpace;
        public byte samplingType;
        public byte compressionRatio;
        public int restartInterval;
    }

    public struct SceJpegEncOutputInfo
    {
        public uint dataSize;
        public uint processedHeight;
    }

    // Negative result for an image the buffers cannot hold.
    private const int ErrorBadImage = unchecked((int)0x80650001);

    // Size the caller allocates as encoder work memory. Kept small; the
    // stand-in never touches it.
    private const int WorkMemorySize = 64;

    // Placeholder handle so the caller sees a non-null handle and calls
    // Delete during its cleanup.
    private static readonly IntPtr DummyHandle = new IntPtr(1);

    public static int LoadModule()
    {
        return 0;
    }

    public static int UnloadModule()
    {
        return 0;
    }

    public static int QueryMemorySize()
    {
        return WorkMemorySize;
    }

    public static int Create(IntPtr memoryAddress, uint memorySize, ref IntPtr handle)
    {
        handle = DummyHandle;
        return 0;
    }

    public static int Delete(IntPtr handle)
    {
        return 0;
    }

    public static int Encode(IntPtr handle, IntPtr param, IntPtr outputInfo, byte[] imageMemAddr, byte[] jpegMemAddr, uint imageMemSize, uint jpegMemSize)
    {
        var p = (SceJpegEncEncodeParam)Marshal.PtrToStructure(param, typeof(SceJpegEncEncodeParam));
        int row = (int)p.imageWidth * 4, height = (int)p.imageHeight, pitch = (int)p.imagePitch;
        if (row <= 0 || height <= 0 || pitch < row || (long)pitch * height > imageMemAddr.Length)
        {
            return ErrorBadImage;
        }
        // Unity expects the bottom row first.
        var pixels = new byte[row * height];
        for (int y = 0; y < height; y++)
        {
            Array.Copy(imageMemAddr, y * pitch, pixels, (height - 1 - y) * row, row);
        }
        GraphicsFormat format = p.pixelFormat == (ushort)SceJpegEncPixelFormat.SCE_JPEG_ENC_PIXEL_FORMAT_B8G8R8A8
            ? GraphicsFormat.B8G8R8A8_SRGB : GraphicsFormat.R8G8B8A8_SRGB;
        byte[] jpeg = ImageConversion.EncodeArrayToJPG(pixels, format, p.imageWidth, p.imageHeight, 0, 75);
        if (jpeg == null || jpeg.Length > jpegMemAddr.Length)
        {
            return ErrorBadImage;
        }
        Array.Copy(jpeg, jpegMemAddr, jpeg.Length);
        Marshal.StructureToPtr(new SceJpegEncOutputInfo { dataSize = (uint)jpeg.Length, processedHeight = p.imageHeight }, outputInfo, false);
        return jpeg.Length;
    }
}
