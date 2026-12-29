// Unity can only decode an image on the main thread, but the game calls the PS4 JPEG decoder from a
// worker thread. Run() hands the work to the next frame and waits for it.

using System;
using System.Collections.Concurrent;
using System.Threading;
using UnityEngine;

public sealed class PortJpegMainThread : MonoBehaviour
{
    private static readonly ConcurrentQueue<Action> Queue = new ConcurrentQueue<Action>();
    private static Thread s_main;

    [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.BeforeSceneLoad)]
    private static void Install()
    {
        s_main = Thread.CurrentThread;
        Application.onBeforeRender -= Pump;
        Application.onBeforeRender += Pump;
        var go = new GameObject("PortJpeg") { hideFlags = HideFlags.HideInHierarchy | HideFlags.DontSave };
        DontDestroyOnLoad(go);
        go.AddComponent<PortJpegMainThread>();
    }

    public static bool Run(Action work)
    {
        if (Thread.CurrentThread == s_main)
        {
            work();
            return true;
        }
        var done = new ManualResetEvent(false);
        int state = 0; // 0 waiting, 1 started, 2 given up
        Queue.Enqueue(() =>
        {
            // after a timeout the caller's buffers belong to the next image
            if (Interlocked.CompareExchange(ref state, 1, 0) != 0)
                return;
            try { work(); }
            finally { done.Set(); }
        });
        if (done.WaitOne(5000))
            return true;
        if (Interlocked.CompareExchange(ref state, 2, 0) == 0)
        {
            Debug.LogWarning("[PortJpeg] main-thread decode work timed out");
            return false;
        }
        done.WaitOne(); // it started just before the timeout: let it finish
        return true;
    }

    private static void Pump()
    {
        Action work;
        while (Queue.TryDequeue(out work))
            work();
    }

    private void Update()
    {
        Pump();
    }
}
